# 合售签注的实现说明

## 默认做法：合售价牌

来带通过封带校验后，带上每份提案都留有提案编号、签注状态（`consented` 已同意 /
`withdrawn` 已撤回）和原始字节范围（左闭右开，带首字节为零），可用
`get endorsements code=<带名>` 查证。柜台选定的默认做法是：

**只要带上存在已同意且各行应付都达到寄卖底价的签注，台员就用 `quote` 表单把这份签注
整体转成一张合售报价，再按 `paired` 模式发布一块合售价牌；同班不再为这条带的实物另出
单售价牌。** 台员只填提案号，分账行从带上留存的记录取出，无需重抄。没有可用签注时
（签注被撤回，或某行应付低于底价），柜台照常走人工单售价牌单卖。

用 `examples/paired.pn` 说明这条默认做法的得失：

- **保住的成交机会**：只能付 820 分的顾客一次买走 17 号青枝和 24 号海铃两件，按签注
  分账，林摊应收 460、石摊应收 360。若按单卖标价合计 1100 分，这位顾客预算不够，
  这笔两位摊主都已签注同意的合售就成交不了。
- **随之失去的机会**：只想买青枝的顾客当班无法单独买 17 号（600 分），海铃 24 号也
  不能单独以 500 分成交——同一班每件实物只挂在一张可成交价牌上，两件都绑在合售
  价牌上，直到价牌到期。

`examples/swapped.pn` 只交换了两条签注的命令字节：提案 5 变成已撤回，提案 8 虽获同意
但石摊应付 290 低于底价 330。这条带没有可用签注，`quote` 会被拒绝（两份签注仍可在
`endorsements` 里查证），柜台照常单卖：17 号按 600 分、24 号按 500 分各挂一张单售
价牌。预算 820 分的顾客按这两张牌买不走两件（合计 1100 分）。

## 来带结构校验

`B` 开一份暂存报价，后接若干 `Q` 应付行，`K`（同意）或 `X`（撤回）封案。导入时
逐字节状态机无关切片地校验：结束标记必须对应当前打开的提案号，签注总额必须等于逐行
应付之和，提案号在同一条带内只能用一次且不可嵌套，每份提案至少涉及两件已登记的不同
胸针，应付行不得落在提案之外，提案打开期间不得再印实物。半条命令、未关闭提案或封带
不符都会让本次导入整体失败，不生成新价牌，也不留下可售实物。相同价带重复导入保留原
记录和字节范围，不新增账本事件。

## 收银找零与重试

收银台收下不低于价牌的现金，找零写入收据（`cash` 实收、`price` 成交价、`change`
找零）。对账视图 `reconcile` 核对 `cash_received - cash_returned == gross`，净入柜
金额等于卖家应收合计。成交以付款编号识别：重启柜台后用相同付款编号和原请求重试，读
回原收据，库存只扣一次，卖家应收只记一次；同一付款编号带不同请求会被拒绝。

## CLI 复验步骤（合售 820 等额成交 + 850 找零成交）

每次 CLI 调用都是一个新柜台进程，等价于重启柜台。先准备表单：

```sh
export PYTHONPATH=src
mkdir -p var/forms
cat > var/forms/quote-5.json <<'EOF'
{"offer": "Pair5", "ribbon": "Morning", "proposal": 5, "authority": "Clerk", "built": 21, "closes": 75}
EOF
cat > var/forms/board.json <<'EOF'
{"board": "Front", "ribbon": "Morning", "offers": ["Pair5"], "mode": "paired", "begins": 22, "steward": "Clerk"}
EOF
```

建账、装带（逐字节与整带各一次，重复导入保留原记录和字节范围）：

```sh
python3 -m pinmarket --market var/paired.sqlite post seller examples/seller-1.json
python3 -m pinmarket --market var/paired.sqlite post seller examples/seller-2.json
python3 -m pinmarket --market var/paired.sqlite load-ribbon Morning examples/paired.pn --chunk 1
python3 -m pinmarket --market var/paired.sqlite load-ribbon Morning examples/paired.pn --chunk 65536
python3 -m pinmarket --market var/paired.sqlite get endorsements code=Morning
```

`endorsements` 应显示提案 5 `consented`/`ok`（460、360 均过底价），提案 8 `withdrawn`。
从来带签注出价牌并发布（无需重抄分账行）：

```sh
python3 -m pinmarket --market var/paired.sqlite post quote var/forms/quote-5.json
python3 -m pinmarket --market var/paired.sqlite post board var/forms/board.json
python3 -m pinmarket --market var/paired.sqlite get labels board=Front now=23
```

从 `labels` 输出取扫码 `code`（合售一口价 820）。**等额成交**：现金 820，找零 0：

```sh
python3 -m pinmarket --market var/paired.sqlite post sale <(echo \
  '{"payment":"Exact1","board":"Front","code":"<扫码code>","minute":23,"cash":820,"buyer":"Guest","clerk":"Clerk"}')
```

**找零成交**（按任务要求另建一份新账本，成交前已重启柜台，顾客多付 30 分）：

```sh
python3 -m pinmarket --market var/change.sqlite post seller examples/seller-1.json
python3 -m pinmarket --market var/change.sqlite post seller examples/seller-2.json
python3 -m pinmarket --market var/change.sqlite load-ribbon Morning examples/paired.pn --chunk 1
python3 -m pinmarket --market var/change.sqlite post quote var/forms/quote-5.json
python3 -m pinmarket --market var/change.sqlite post board var/forms/board.json
cat > var/forms/sale-change.json <<'EOF'
{"payment":"Walkup1","board":"Front","code":"<扫码code>","minute":23,"cash":850,"buyer":"Guest","clerk":"Clerk"}
EOF
python3 -m pinmarket --market var/change.sqlite post sale var/forms/sale-change.json
```

收据中 `cash` 850、`price` 820、`change` 30。重启后重试同一付款编号和原请求，读回
原收据；库存只扣一次、卖家应收只记一次：

```sh
python3 -m pinmarket --market var/change.sqlite post sale var/forms/sale-change.json   # 重试，返回同一 receipt
python3 -m pinmarket --market var/change.sqlite get slip code=<receipt>                 # PRICE 820 / TENDER 850 / CHANGE 30
python3 -m pinmarket --market var/change.sqlite get stock counter=East at=23            # {"sold": 2}
python3 -m pinmarket --market var/change.sqlite get statement vendor=1 through=30       # 林摊应收 460
python3 -m pinmarket --market var/change.sqlite get statement vendor=2 through=30       # 石摊应收 360
python3 -m pinmarket --market var/change.sqlite get reconcile counter=East at=23
# cash_received 850 - cash_returned 30 = gross 820 = 460 + 360，alerts 为空
```

## HTTP 复验步骤

```sh
python3 -m pinmarket --market var/http.sqlite serve --port 19290
```

```sh
curl -X POST localhost:19290/intake/seller -d @examples/seller-1.json
curl -X POST localhost:19290/intake/seller -d @examples/seller-2.json
# 整带一次导入（chunks 为十六进制块列表，逐字节导入则每块一个字节）
curl -X POST localhost:19290/intake/ribbon -d '{"ribbon":"Morning","counter":"East","minute":20,"chunks":["<paired.pn 的 hex>"]}'
curl 'localhost:19290/report/endorsements?code=Morning'
curl -X POST localhost:19290/intake/quote -d @var/forms/quote-5.json
curl -X POST localhost:19290/intake/board -d @var/forms/board.json
curl 'localhost:19290/report/labels?board=Front&now=23'
curl -X POST localhost:19290/intake/sale -d '{"payment":"Web1","board":"Front","code":"<扫码code>","minute":23,"cash":850,"buyer":"Guest","clerk":"Clerk"}'
curl -X POST localhost:19290/intake/sale -d '<同上 JSON>'          # 重试，读回原收据
curl 'localhost:19290/report/slip?code=<receipt>'
curl 'localhost:19290/report/reconcile?counter=East&at=23'
```

## swapped.pn 复验（照常单卖）

```sh
python3 -m pinmarket --market var/swap.sqlite post seller examples/seller-1.json
python3 -m pinmarket --market var/swap.sqlite post seller examples/seller-2.json
python3 -m pinmarket --market var/swap.sqlite load-ribbon Morning examples/swapped.pn --chunk 1
python3 -m pinmarket --market var/swap.sqlite get endorsements code=Morning
# 提案 5 withdrawn、提案 8 below_floor，均可查证
python3 -m pinmarket --market var/swap.sqlite post quote var/forms/quote-5.json
# {"error": "proposal was withdrawn and cannot be priced"}
```

此时走人工单售价牌：`post offer` 各录 17 号 600 分、24 号 500 分（`kind` 为
`single`），`post board` 用 `mode` `single` 发布，顾客可单买 17 号付 600 分
（或付 630 找零 30），林摊应收 600，24 号仍按 500 分可售。
