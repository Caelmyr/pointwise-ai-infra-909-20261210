# 珐琅胸针寄卖柜台

## 本机测试与 CLI

从项目目录执行，使用 Python 3.11 标准库。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
PYTHONPATH=src python3 -m pinmarket demo
PYTHONPATH=src python3 -m pinmarket bench --rows 185 --chunk 13 --loops 5
PYTHONPATH=src python3 -m pinmarket fuzz --rows 141 --loops 35
```

`demo` 以逐字节来带登记青枝胸针，完成现金成交，并用新柜台对象读回收据和寄卖人应收。`bench` 衡量来带扫描。`fuzz` 使用固定种子复查分块扫描的逐项结果与字节范围。

## 柜台操作

写入用 `post` 读取 JSON，查询用 `get`。命令 `load-ribbon` 读取本地原始价带并模拟读取分片。

```sh
export PYTHONPATH=src
python3 -m pinmarket --market var/east.sqlite post seller examples/seller-1.json
python3 -m pinmarket --market var/east.sqlite load-ribbon Morning examples/ordinary.pn --chunk 1
python3 -m pinmarket --market var/east.sqlite get stock counter=East at=20
python3 -m pinmarket --market var/east.sqlite get menu
python3 -m pinmarket --market var/east.sqlite serve --port 19290
```

HTTP 使用 `/intake/<form>` 和 `/report/<view>`，在 `/menu` 可查表单名、查询和参数。参见 [协议与字段](docs/SPEC.md) 和 [账本设计](docs/DESIGN.md)。来带合售签注的默认出价做法、找零成交与复验步骤见 [合售签注的实现说明](docs/ENDORSEMENTS.md)。

## 可选 Docker Compose

本地已有 Python 基础镜像时可构建。柜台端口为 `19290`，由命名卷保存市场账本。

```sh
docker compose up --build
```
