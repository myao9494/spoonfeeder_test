<!--
 * 仕様: BOM仕様ドキュメント (bom_spec.md) - コスト・区分拡張版
 * 用途: BOMの親子階層の展開アルゴリズム、数量（員数）の乗算集計方法、
 *       アセンブリ積上単価（再帰）計算、および新旧BOMのコスト改定要約ロジックの詳細設計。
 -->

# BOM管理システム 設計ドキュメント

本ドキュメントでは、BOMの階層展開・積上コスト計算アルゴリズム、および改定前後のコスト差分抽出ロジックについて解説します。

## 1. アセンブリの積上単価（Rollup Cost）計算アルゴリズム

各アセンブリ（`ASSY`）の積上単価は、その配下にある子要素の「員数 × 単体単価（またはアセンブリ積上単価）」の総和に、アセンブリ自体の組立・管理費（`Cost`）を加算したものです。

### 1.1 再帰木（ボトムアップ）計算ロジック
BOMは階層インデント列（`0`, `1`, `2`）の順序付きリストとして表されています。アセンブリの親子関係をツリー構造として構築し、ポストオーダー（帰りがけ順）走査でボトムアップに計算します。

1. **ツリーの構築**:
   - 階層インデントに基づいて、各要素の親子関係を定義したツリーノード構造を作成します。
2. **積上計算 (ボトムアップ)**:
   - 各ノード $N$ の積上単価 $RC(N)$ を以下のように計算します。
     - $N$ が末端部品（`MANUFACTURED` または `PURCHASED`）の場合：
       $$RC(N) = \text{Cost}(N)$$
     - $N$ がアセンブリ（`ASSY`）の場合：
       $$RC(N) = \sum_{C \in \text{Children}(N)} (\text{Quantity}(C) \times RC(C)) + \text{Cost}(N)$$
       *(※ここで $\text{Quantity}(C)$ は、親アセンブリ1個あたりに対する員数です)*

### 1.2 計算例 (BOM V1)
```mermaid
graph TD
    MAIN_ASSY["MAIN_ASSY (ASSY)<br>組立費: 0<br>積上単価: 16780円"] --> SUB_ASSY_A["SUB_ASSY_A (ASSY)<br>組立費: 0<br>積上単価: 6800円"]
    MAIN_ASSY --> PART_B["PART_B (MANU)<br>単価: 3200円"]
    MAIN_ASSY --> PART_C["PART_C (PURCH)<br>単価: 120円"]
    MAIN_ASSY --> BASE_PLATE["BASE_PLATE (MANU)<br>単価: 8500円"]
    
    SUB_ASSY_A --> PART_A1["PART_A1 (MANU)<br>単価: 1500円"]
    SUB_ASSY_A --> PART_A2["PART_A2 (MANU)<br>単価: 2300円"]
```

- **SUB_ASSY_A の積上単価**:
  $$RC(\text{SUB\_ASSY\_A}) = (3 \times 1500) + (1 \times 2300) + 0 = 4500 + 2300 = 6800\text{円}$$
- **MAIN_ASSY の積上単価**:
  $$RC(\text{MAIN\_ASSY}) = (2 \times RC(\text{SUB\_ASSY\_A})) + (1 \times 3200) + (4 \times 120) + (1 \times 8500) + 0$$
  $$= (2 \times 6800) + 3200 + 480 + 8500 = 13600 + 3200 + 480 + 8500 = 25780\text{円}$$

---

## 2. 区分別（内作/購入）総コスト集計

システム全体の総コストを部品区分（内作品: `MANUFACTURED` / 購入品: `PURCHASED`）ごとに分類して集計します。

- **総コスト（Total Cost）**:
  各部品の「総所要数量（Total Quantity）」に「単体単価（Cost）」を掛け合わせます。
  $$\text{Total Cost} = \text{Total Quantity} \times \text{Cost}$$
- **区分別合計コスト**:
  `Type`（`MANUFACTURED` または `PURCHASED`）ごとに総コストを合算します。
  - **内作総コスト**: $\sum_{p \in \text{MANUFACTURED}} \text{Total Cost}(p)$
  - **購入総コスト**: $\sum_{p \in \text{PURCHASED}} \text{Total Cost}(p)$
  - **合計総コスト**: 内作総コスト + 購入総コスト（+ アセンブリ自身の組立費があればそれも合算）

---

## 3. コスト改定要約 (Cost Revision Summary)

設計変更に伴い、旧BOM (`v1`) と新BOM (`v2`) の間で発生したコストの増減を分類別に集計します。

手配表と同様に、新旧の総コストを比較し、コスト増減額（差分コスト = 新 - 旧）を算出します。これにより、設計変更がプロジェクト全体の予算（特に内作費・外注購入費）に与えた影響を明確にします。

| 区分 (Category) | 旧総コスト (Old Total Cost) | 新総コスト (New Total Cost) | 差分コスト (Diff Cost) |
| :--- | :---: | :---: | :---: |
| **内作品 (MANUFACTURED)** | $\text{Old Manu Cost}$ | $\text{New Manu Cost}$ | $\text{New} - \text{Old}$ |
| **購入品 (PURCHASED)** | $\text{Old Purch Cost}$ | $\text{New Purch Cost}$ | $\text{New} - \text{Old}$ |
| **合計 (TOTAL)** | $\text{Old Total}$ | $\text{New Total}$ | $\text{New} - \text{Old}$ |
