# 来带样例

`ordinary.pn` 只有 17 号青枝胸针。`paired.pn` 与 `swapped.pn` 各有 17 号青枝和 24 号海铃，以及两份寄卖人合报价目备注。两带均登记林摊为寄卖人 1、石摊为寄卖人 2。导入前分别执行 `post seller` 读取两份卖家表。使用不同账本分别装带。

可用 `get ribbon code=Morning` 打印原始报文解码，用 `get ribbon-marks code=Morning` 查看字节区间、封条和备注计数，用 `get endorsements code=Morning` 查证签注状态与可用性。`paired.pn` 的提案 5 已同意且各行过底价，可用 `post quote` 直接出合售价牌；`swapped.pn` 没有可用签注，柜台照常走人工单售价牌。人工价牌的字段见接口文档，完整复验步骤见 `docs/ENDORSEMENTS.md`。
