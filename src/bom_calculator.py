"""
仕様: BOM数量・コスト計算・手配表出力の実装 (bom_calculator.py)
用途: pandasを用いて、クレンジングされたBOMデータから親子関係（階層）を展開し、
      各部品の総所要数量および総コストを算出して、手配表やコスト集計結果を出力する。
"""

import pandas as pd


def calculate_bom_quantities(df: pd.DataFrame) -> pd.DataFrame:
    """BOMのインデント階層を展開し、各部品の総所要数量（累積数量）および総コストを計算する"""
    result_df = df.copy()
    
    # 総数量を保持する列を初期化
    result_df["Total Quantity"] = 0
    
    # 階層レベルを追跡するためのスタック
    # stack[L] は、レベル L における累積総数量を保持する
    stack = []
    
    levels = ["0", "1", "2"]
    
    for idx, row in result_df.iterrows():
        # 現在の行の階層レベルを取得 (0, 1, 2のいずれか)
        resolved_level = -1
        for lv_idx, lv_name in enumerate(levels):
            if row[lv_name] == "x":
                resolved_level = lv_idx
                break
        
        if resolved_level == -1:
            raise ValueError(f"行 {idx}: 階層レベルが特定できません。")
            
        qty = row["Quantity"]
        
        if resolved_level == 0:
            # ルートレベルの場合はスタックをクリアし、自身の数量をセット
            stack = [qty]
            total_qty = qty
        else:
            # 中間・末端レベルの場合
            # スタックの長さを親レベル (resolved_level - 1) までに調整
            if len(stack) > resolved_level:
                stack = stack[:resolved_level]
            elif len(stack) < resolved_level:
                # バリデーションを通過していればここには来ないはずだが、念のため
                raise ValueError(f"行 {idx}: 不正な親子構造が検出されました。")
                
            # 親アセンブリの累積数量を取得
            parent_qty = stack[resolved_level - 1]
            total_qty = parent_qty * qty
            stack.append(total_qty)
            
        # 計算された総数量を設定
        result_df.at[idx, "Total Quantity"] = total_qty
        
    # 各部品の総コスト（総数量 * 単価）を算出
    result_df["Total Cost"] = result_df["Total Quantity"] * result_df["Cost"]
    
    return result_df


def generate_order_sheet(df: pd.DataFrame) -> pd.DataFrame:
    """手配対象が True の部品を抽出し、部品番号ごとに総数量を集計した手配表を出力する"""
    if "Total Quantity" not in df.columns:
        raise ValueError("入力DataFrameに 'Total Quantity' 列がありません。calculate_bom_quantities を先に実行してください。")
        
    # 手配対象が True の部品のみをフィルタリング
    order_targets = df[df["手配対象"] == True]
    
    # 部品番号 (Parts no) でグループ化し、総数量 (Total Quantity) を合計
    order_sheet = order_targets.groupby("Parts no", as_index=False)["Total Quantity"].sum()
    
    return order_sheet


def calculate_summary_costs(df: pd.DataFrame) -> dict:
    """区分（内作/購入）別の総コストを集計する"""
    if "Total Cost" not in df.columns:
        raise ValueError("入力DataFrameに 'Total Cost' 列がありません。calculate_bom_quantities を先に実行してください。")
        
    # 内作品 (MANUFACTURED) と購入品 (PURCHASED) の総コストを集計
    manu_cost = df[df["Type"] == "MANUFACTURED"]["Total Cost"].sum()
    purch_cost = df[df["Type"] == "PURCHASED"]["Total Cost"].sum()
    
    # numpyの型をPython標準型にキャスト
    manu_cost = int(manu_cost)
    purch_cost = int(purch_cost)
    total_cost = manu_cost + purch_cost
    
    return {
        "MANUFACTURED": manu_cost,
        "PURCHASED": purch_cost,
        "TOTAL": total_cost
    }


def calculate_rollup_costs(df: pd.DataFrame) -> dict:
    """アセンブリ積上単価をボトムアップで逆順走査により再帰的に計算する"""
    rollup_costs = {}
    
    levels = ["0", "1", "2"]
    
    # 各レベルの直下の子要素の「員数 * RC(積上コスト)」の累積和を保持するバッファ
    children_sum = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0}
    
    # リストを逆順で走査
    for idx in reversed(range(len(df))):
        row = df.iloc[idx]
        parts_no = row["Parts no"]
        part_type = row["Type"]
        qty = int(row["Quantity"])
        cost = int(row["Cost"])
        
        # レベルの特定
        resolved_level = -1
        for lv_idx, lv_name in enumerate(levels):
            if row[lv_name] == "x":
                resolved_level = lv_idx
                break
                
        if resolved_level == -1:
            continue
            
        if part_type == "ASSY":
            # アセンブリの場合、その直下レベルの累積子要素コストを取得
            sub_cost = children_sum[resolved_level + 1]
            # 自身の積上単価 = 子要素コスト + 自身自身の組立費(Cost)
            rollup_cost = sub_cost + cost
            rollup_costs[parts_no] = rollup_cost
            
            # 使用した子レベルのバッファをリセット
            children_sum[resolved_level + 1] = 0
            # 自身の親レベルに対して「自身の員数 * 自身の積上単価」を寄与
            children_sum[resolved_level] += qty * rollup_cost
        else:
            # 末端部品の場合、親レベルに対して「自身の員数 * 自身の単価」を寄与
            children_sum[resolved_level] += qty * cost
            
    return rollup_costs
