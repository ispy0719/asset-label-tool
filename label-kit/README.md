# label-kit · 资产标签套件（60×40mm）

上海市黄浦区香山中医医院（黄家路院区） · 固定资产标签的**定稿版式 + 可复用代码**。做打印功能时直接调这里。

| 文件 | 作用 |
|---|---|
| `DESIGN.md` | **设计规范全文**：版面坐标、字号、二维码硬约束、数据规则、打印参数、验收闸门、踩坑记录 |
| `label_renderer.py` | 渲染器：数据 → PIL Image，不依赖打印机 |
| `zpl_printer.py` | 打印器：Image → ZPL → 直发打印机队列 |

已验证：渲染结果与实机打样（DASCOM DL-210Z，203dpi）**逐像素一致**；全表 1254 台体检 0 问题。

---

## 快速开始

```bash
python label_renderer.py     # 自检：读表 → 出 6 张极端样张 → 双档扫码校验
```

```python
from label_renderer import LabelRenderer, load_rows, pick_samples, verify
from zpl_printer import print_labels

# 1. 取数据（自动跳过无财政编号的行，型号自动去「另附」）
rows = load_rows(r"C:\...\信息资产（新）xlsx(1).xlsx")

# 2. 出稿预览 300dpi
r = LabelRenderer(dpi=300)
img = r.render(rows[0])
img.save("preview.png", dpi=(300, 300))

# 3. 实际打印（内部按打印机 203dpi 重渲染 → 双档校验 → 发 ZPL）
print_labels([rows[0]], printer="DASCOM DL-210Z")

# 4. 全量出稿前先体检，确认没有溢出
for it in rows:
    assert not r.audit(it), (it["cz"], r.audit(it))
```

`item` 结构（`load_rows` 的返回元素）：

```python
{"row": 2, "dept": "信息科（黄）（设备科）", "name": "网络审计",
 "model": "天融信：TopAudit", "date": "2025-11-19",
 "cz": "310101E78803438219000001", "zc": "06-71-1-6-07-0306-0006"}
```

自己组装数据也行，只要建好这 7 个键即可。

---

## 三条不能动的地方

改版式、改字号、改二维码内容之前，先看 `DESIGN.md` 第三、六节。这三条是实测出来的，不是偏好：

1. **二维码边长必须按模块数算，最小 18.5mm**
   全 7 字段方案的模块数是 65~85（不是 33）。13.5mm 在 203dpi 热敏打印后扫不出来——每模块不足 2 个打印点会被点扩散糊成一片。代码里 `qr_size_mm()` 已封好，别改成固定值。

2. **24 位财政编号必须拆两行**
   单行塞进 36mm，字号会掉到 2.9mm，比资产编号还小，主标识地位没了。拆 12+12 反而能用 4.0mm。

3. **必须按打印机 dpi 原生渲染，不能降采样**
   拿 300dpi 图缩到 203dpi，中文细笔画和二维码模块边缘会被插值糊掉。`render_at_printer_dpi()` 已经处理，别自己传 300dpi 的图去打印。

---

## 依赖

```
openpyxl       读资产表
pillow         渲染
qrcode         二维码生成
zxing-cpp      校验（可选，缺省时 verify() 返回 skipped）
```

`pywin32` **不需要** —— 打印走纯 `ctypes` 调 `winspool.drv`。

---

## 还没定的事

- 362 行无财政编号的资产要不要用资产编号兜底出标签
- 27 台型号为空的，保留「型号：」行还是隐藏
- 第 195 行那台「另附」清单型设备的型号怎么取
- 要不要 PDF 拼版输出（A4 排 3×6）
