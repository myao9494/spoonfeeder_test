"""
仕様: BOM差分・手配差分・コスト改定要約の実装 (bom_differ.py)
用途: pandasを用いて、設計改定された新旧のBOMデータおよび手配表を比較し、
      追加・変更・削除された属性や手配数、コストの差分情報を抽出する。
"""

import numpy as np
import pandas as pd


def diff_bom(old_df: pd.DataFrame, new_df: pd.DataFrame) -> pd.DataFrame:
    """新旧のBOM DataFrameを比較し、各行に差分ステータス (ADD/MOD/DEL/UNCHANGED) を付与したDataFrameを返す"""
    # 部品番号を主キー（インデックス）として設定
    old_indexed = old_df.set_index("Parts no")
    new_indexed = new_df.set_index("Parts no")

    # 比較対象の属性列
    compare_cols = [
        "Quantity",
        "Cost",
        "Material",
        "手配対象",
        "Designer",
        "0",
        "1",
        "2",
    ]

    # 両方に存在する部品を抽出し、指定列で差分（MOD）を判定
    common_idx = old_indexed.index.intersection(new_indexed.index)
    old_common = old_indexed.loc[common_idx, compare_cols]
    new_common = new_indexed.loc[common_idx, compare_cols]

    # pandas.compare を用いて差分のある行のインデックスを取得
    diff_df = old_common.compare(new_common)
    mod_idx = diff_df.index

    # 全体を外部結合してベースを作成
    merged = pd.merge(
        old_df, new_df, on="Parts no", how="outer", suffixes=("_old", "_new")
    )

    # 【高速化ポイント1】iterrowsを使わず、条件配列（np.select）でステータスを一括判定
    cond_list = [
        merged["Quantity_old"].isna(),  # 新のみ存在
        merged["Quantity_new"].isna(),  # 旧のみ存在
        merged["Parts no"].isin(mod_idx),  # 両方存在し、差分あり
    ]
    choice_list = ["ADD", "DEL", "MOD"]

    merged["Status"] = np.select(cond_list, choice_list, default="UNCHANGED")

    # 【高速化ポイント2】新しいデータがあるかどうかの判定フラグ（ベクトル化）
    is_new_exist = merged["Quantity_new"].notna()

    # 出力データの組み立て
    result_df = pd.DataFrame(
        {"Parts no": merged["Parts no"], "Status": merged["Status"]}
    )

    # 抽出したい列のリスト
    target_cols = [
        "0",
        "1",
        "2",
        "Quantity",
        "Material",
        "Description_JA",
        "Designer",
        "Cost",
        "手配対象",
        "Type",
    ]

    # 【高速化ポイント3】ループを回さず、np.whereで新旧の列を一括切り替え
    for col in target_cols:
        col_old = f"{col}_old"
        col_new = f"{col}_new"

        # 列が存在するかチェックしつつ、新データがあれば新、なければ旧を採用
        val_new = merged[col_new] if col_new in merged.columns else ""
        val_old = merged[col_old] if col_old in merged.columns else ""

        result_df[col] = np.where(is_new_exist, val_new, val_old)
        # NaNを空文字に置換
        result_df[col] = result_df[col].fillna("")

    # 順序の調整：新しいBOMの並び順を優先し、削除された部品(DEL)を末尾に追加する
    new_parts_order = list(new_df["Parts no"])
    deleted_parts = list(result_df[result_df["Status"] == "DEL"]["Parts no"])
    final_order = new_parts_order + deleted_parts

    result_df = (
        result_df.set_index("Parts no").reindex(final_order).reset_index()
    )

    return result_df



def diff_order_sheets(old_order: pd.DataFrame, new_order: pd.DataFrame) -> pd.DataFrame:
    """新旧の手配表 DataFrame を比較し、手配数量の差分とアクションステータスを抽出する"""
    # 部品番号で外部結合
    merged = pd.merge(
        old_order, new_order, 
        on="Parts no", 
        how="outer", 
        suffixes=("_old", "_new")
    )
    
    # 欠損数量を0で埋める
    merged["Total Quantity_old"] = merged["Total Quantity_old"].fillna(0).astype(int)
    merged["Total Quantity_new"] = merged["Total Quantity_new"].fillna(0).astype(int)
    
    # 新しい列を計算
    merged["Old Quantity"] = merged["Total Quantity_old"]
    merged["New Quantity"] = merged["Total Quantity_new"]
    merged["Diff Quantity"] = merged["New Quantity"] - merged["Old Quantity"]
    
    # 差分ステータスを初期化
    merged["Status"] = "UNCHANGED"
    
    for idx, row in merged.iterrows():
        old_q = row["Old Quantity"]
        new_q = row["New Quantity"]
        diff_q = row["Diff Quantity"]
        
        if old_q == 0 and new_q > 0:
            merged.at[idx, "Status"] = "ADD"
        elif old_q > 0 and new_q == 0:
            merged.at[idx, "Status"] = "DEL"
        elif old_q > 0 and new_q > 0 and diff_q != 0:
            merged.at[idx, "Status"] = "MOD"
            
    # UNCHANGED（数量に変化がない）データを除去して差分のみを抽出
    diff_order = merged[merged["Status"] != "UNCHANGED"].copy()
    
    # 必要な列のみを選択して返す
    output_cols = ["Parts no", "Status", "Old Quantity", "New Quantity", "Diff Quantity"]
    return diff_order[output_cols].reset_index(drop=True)


def calculate_cost_revision_summary(old_df: pd.DataFrame, new_df: pd.DataFrame) -> dict:
    """新旧BOMデータから、それぞれ総コストを算出し、改定による区分別および全体のコスト増減要約を返す"""
    from src.bom_calculator import calculate_bom_quantities, calculate_summary_costs
    
    # 新旧それぞれの数量および総コストを算出
    old_qty = calculate_bom_quantities(old_df)
    new_qty = calculate_bom_quantities(new_df)
    
    # 新旧それぞれの区分別コストサマリーを取得
    old_summary = calculate_summary_costs(old_qty)
    new_summary = calculate_summary_costs(new_qty)
    
    summary = {}
    categories = ["MANUFACTURED", "PURCHASED", "TOTAL"]
    
    for cat in categories:
        old_cost = old_summary[cat]
        new_cost = new_summary[cat]
        diff_cost = new_cost - old_cost
        
        summary[cat] = {
            "Old Cost": old_cost,
            "New Cost": new_cost,
            "Diff Cost": diff_cost
        }
        
    return summary
