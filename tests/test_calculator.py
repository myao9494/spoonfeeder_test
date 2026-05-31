"""
仕様: BOM数量計算・手配表出力 テストコード (test_calculator.py)
用途: クレンジングされたBOMデータから、アセンブリ階層を展開して各部品の総所要数量を計算し、
      手配対象部品をまとめた手配表を出力する機能のテスト。
"""

import os
import pytest
import pandas as pd
import numpy as np
from src.bom_validator import load_and_validate_bom
from src.bom_calculator import calculate_bom_quantities, generate_order_sheet

# テストデータのパス
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V1_CSV_PATH = os.path.join(BASE_DIR, "data", "bom_v1_dirty.csv")


def test_calculate_bom_quantities():
    """アセンブリ階層の展開による累積数量（総所要数）および総コストの計算をテスト"""
    clean_df = load_and_validate_bom(V1_CSV_PATH)
    qty_df = calculate_bom_quantities(clean_df)
    
    # 戻り値がDataFrameであることを確認
    assert isinstance(qty_df, pd.DataFrame)
    
    # 総数量「Total Quantity」と「Total Cost」列が追加されていることを確認
    assert "Total Quantity" in qty_df.columns
    assert "Total Cost" in qty_df.columns
    
    # 各部品の総所要数量が正しく計算されているか確認
    parts_qty = qty_df.set_index("Parts no")["Total Quantity"].to_dict()
    assert parts_qty["MAIN_ASSY"] == 1
    assert parts_qty["SUB_ASSY_A"] == 2
    assert parts_qty["PART_A1"] == 6
    assert parts_qty["PART_A2"] == 2
    assert parts_qty["PART_B"] == 1
    assert parts_qty["PART_C"] == 4
    assert parts_qty["BASE_PLATE"] == 1

    # 各部品の総コストが正しく計算されているか確認
    parts_cost = qty_df.set_index("Parts no")["Total Cost"].to_dict()
    assert parts_cost["MAIN_ASSY"] == 0
    assert parts_cost["SUB_ASSY_A"] == 0
    assert parts_cost["PART_A1"] == 9000     # 6 * 1500
    assert parts_cost["PART_A2"] == 4600     # 2 * 2300
    assert parts_cost["PART_B"] == 3200      # 1 * 3200
    assert parts_cost["PART_C"] == 480       # 4 * 120
    assert parts_cost["BASE_PLATE"] == 8500   # 1 * 8500


def test_generate_order_sheet():
    """手配対象の部品のみを抽出し、数量を集計した手配表の出力をテスト"""
    clean_df = load_and_validate_bom(V1_CSV_PATH)
    qty_df = calculate_bom_quantities(clean_df)
    order_df = generate_order_sheet(qty_df)
    
    # 戻り値がDataFrameであることを確認
    assert isinstance(order_df, pd.DataFrame)
    
    # 必須列が存在することを確認
    assert "Parts no" in order_df.columns
    assert "Total Quantity" in order_df.columns
    
    # 手配表のインデックスをParts noにして辞書化
    orders = order_df.set_index("Parts no")["Total Quantity"].to_dict()
    
    # 手配対象部品（PART_A1, PART_B）が含まれていること
    assert "PART_A1" in orders
    assert "PART_B" in orders
    
    # 手配対象外部品（MAIN_ASSY, SUB_ASSY_A, PART_A2, BASE_PLATE）が含まれていないこと
    assert "MAIN_ASSY" not in orders
    assert "SUB_ASSY_A" not in orders
    assert "PART_A2" not in orders
    assert "BASE_PLATE" not in orders
    
    # 集計数量が正しいこと
    assert orders["PART_A1"] == 6
    assert orders["PART_B"] == 1
    assert orders["PART_C"] == 4


def test_calculate_summary_costs():
    """区分（内作/購入）別の総コスト集計をテスト"""
    from src.bom_calculator import calculate_summary_costs
    clean_df = load_and_validate_bom(V1_CSV_PATH)
    qty_df = calculate_bom_quantities(clean_df)
    
    summary = calculate_summary_costs(qty_df)
    
    assert isinstance(summary, dict)
    assert summary["MANUFACTURED"] == 25300  # 9000 + 4600 + 3200 + 8500
    assert summary["PURCHASED"] == 480       # 480
    assert summary["TOTAL"] == 25780          # 25300 + 480


def test_calculate_rollup_costs():
    """アセンブリ積上単価（再帰）の計算をテスト"""
    from src.bom_calculator import calculate_rollup_costs
    clean_df = load_and_validate_bom(V1_CSV_PATH)
    
    rollup = calculate_rollup_costs(clean_df)
    
    assert isinstance(rollup, dict)
    # SUB_ASSY_A 積上単価: 3 * 1500 + 1 * 2300 = 6800
    assert rollup["SUB_ASSY_A"] == 6800
    # MAIN_ASSY 積上単価: 2 * 6800 + 1 * 3200 + 4 * 120 = 17280
    assert rollup["MAIN_ASSY"] == 17280
