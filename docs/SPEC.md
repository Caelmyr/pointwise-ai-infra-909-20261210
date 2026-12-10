# 来带格式与柜台表单

## PN1 字节带

价带以 ASCII `PN1` 起首。每条命令从操作字节之后读取参数。金额采用无符号大端两个字节，文本长度按 UTF-8 字节计，数字标记和长度均为无符号字节。原始偏移由价带首字节的零开始；每段记录保留左闭右开的范围。

| 命令 | 参数 | 含义 |
|---|---|---|
| `I` | 胸针号、卖家号、标价、底价、名称字节数、名称 | 登记一件实物 |
| `M` | 备注字节数、备注 | 柜台随带文字 |
| `B` | 提案号 | 合售备注起点 |
| `Q` | 胸针号、应付分账 | 书面报价行 |
| `K` | 提案号、金额 | 同意签注 |
| `X` | 提案号、金额 | 撤回签注 |
| `Z` | 实物数、签注数 | 封带 |

文本须是 1 到 96 字节的非空可打印 UTF-8。实物号和卖家号从 1 开始，标价不得低于正整数底价。封带核查实物记录数和签注记录数。一条带最多接收 65536 字节。重复实物编号、半条命令和封带后尾字节会使本次导入失败。

## 写入路径

HTTP 请求正文是 JSON 对象，CLI 用同一表单名和字段。分钟是当班时钟，所有区间端点包含在内。

| 表单名 | 字段 | 入账动作 |
|---|---|---|
| `seller` | `vendor name counter opens closes` | 登记一个寄卖账户 |
| `ribbon` | `ribbon counter minute chunks` | 从十六进制块接收来带 |
| `offer` | `offer ribbon kind authority built closes lines` | 记录人工授权报价，行有 `pin payout` |
| `board` | `board ribbon offers mode begins steward` | 发布收银可扫描的柜台价牌 |
| `sale` | `payment board code minute cash buyer clerk` | 消耗实物并结算，可重打收据 |
| `remittance` | `transfer vendor amount at steward` | 将已确认的应收转付给寄卖人 |

`kind` 与 `mode` 使用 `single` 或 `paired`。单售价牌以原标价发布，合售的每行金额必须高于或等于其寄卖底价。柜台价牌覆盖同带全部实物，每个胸针仅在一张价牌上可用。到期或已售的价牌不可再成交。已售收据中包含付款、交易价格、找零字段和寄卖人应收。

`GET /report/stock` 查询实物状态，`/report/labels` 查询可扫码价牌，`/report/slip` 重打成交收据，`/report/statement` 读卖家资金，`/report/reconcile` 对实收和出库复核。`GET /menu` 支持查询所需参数。HTTP 成功返回 200，输入出错返回 400，入口或记录不存在返回 404，账本错误返回 503。
