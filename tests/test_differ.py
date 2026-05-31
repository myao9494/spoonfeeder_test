"""
仕様: BOM差分・手配差分 テストコード (test_differ.py)
用途: 設計改定された新旧BOMの属性差分（ADD/MOD/DEL）、および
      新旧手配表の差分数量（追加手配、手配キャンセル、数量増減）を計算する機能のテスト。
"""

import os
import pytest
import pandas as pd
from src.bom_validator import load_and_validate_bom
from src.bom_calculator import calculate_bom_quantities, generate_order_sheet
from src.bom_differ import diff_bom, diff_order_sheets

# テストデータのパス
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V1_CSV_PATH = os.path.join(BASE_DIR, "data", "bom_v1_dirty.csv")
V2_CSV_PATH = os.path.join(BASE_DIR, "data", "bom_v2_dirty.csv")


def test_diff_bom():
    """新旧BOMの比較と差分ステータスの付与をテスト"""
    old_clean = load_and_validate_bom(V1_CSV_PATH)
    new_clean = load_and_validate_bom(V2_CSV_PATH)
    
    diff_df = diff_bom(old_clean, new_clean)
    
    assert isinstance(diff_df, pd.DataFrame)
    assert "Status" in diff_df.columns
    
    # 部品番号をインデックスにして検証
    diff_dict = diff_df.set_index("Parts no")["Status"].to_dict()
    
    # 1. 新規部品 PART_A3 が追加されていること
    assert diff_dict["PART_A3"] == "ADD"
    
    # 2. 数量変更のあった PART_A1 が変更(MOD)になっていること
    assert diff_dict["PART_A1"] == "MOD"
    
    # 3. 手配対象フラグやコストの変更があった PART_B が変更(MOD)になっていること
    assert diff_dict["PART_B"] == "MOD"
    
    # 4. 手配対象フラグが変更された BASE_PLATE が変更(MOD)になっていること
    assert diff_dict["BASE_PLATE"] == "MOD"
    
    # 5. 単価変更のあった PART_C が変更(MOD)になっていること
    assert diff_dict["PART_C"] == "MOD"

    # 6. 変更のない MAIN_ASSY が UNCHANGED になっていること
    assert diff_dict["MAIN_ASSY"] == "UNCHANGED"


def test_diff_order_sheets():
    """新旧手配表の数量差分と手配アクション（追加手配・キャンセル）の抽出をテスト"""
    # V1手配表の作成
    old_clean = load_and_validate_bom(V1_CSV_PATH)
    old_qty = calculate_bom_quantities(old_clean)
    old_order = generate_order_sheet(old_qty)
    
    # V2手配表の作成
    new_clean = load_and_validate_bom(V2_CSV_PATH)
    new_qty = calculate_bom_quantities(new_clean)
    new_order = generate_order_sheet(new_qty)
    
    diff_order = diff_order_sheets(old_order, new_order)
    
    assert isinstance(diff_order, pd.DataFrame)
    
    # 必要列の確認
    required_cols = ["Parts no", "Status", "Old Quantity", "New Quantity", "Diff Quantity"]
    for col in required_cols:
        assert col in diff_order.columns
        
    diff_dict = diff_order.set_index("Parts no").to_dict(orient="index")
    
    # 1. PART_A1 の数量が 6 から 8 に変更 (MOD)
    assert diff_dict["PART_A1"]["Status"] == "MOD"
    assert diff_dict["PART_A1"]["Old Quantity"] == 6
    assert diff_dict["PART_A1"]["New Quantity"] == 8
    assert diff_dict["PART_A1"]["Diff Quantity"] == 2
    
    # 2. PART_A3 が新規追加 (ADD)
    assert diff_dict["PART_A3"]["Status"] == "ADD"
    assert diff_dict["PART_A3"]["Old Quantity"] == 0
    assert diff_dict["PART_A3"]["New Quantity"] == 4
    assert diff_dict["PART_A3"]["Diff Quantity"] == 4
    
    # 3. BASE_PLATE が新規追加（手配対象に追加） (ADD)
    assert diff_dict["BASE_PLATE"]["Status"] == "ADD"
    assert diff_dict["BASE_PLATE"]["Old Quantity"] == 0
    assert diff_dict["BASE_PLATE"]["New Quantity"] == 1
    assert diff_dict["BASE_PLATE"]["Diff Quantity"] == 1
    
    # 4. PART_B が削除（手配対象外に変更） (DEL)
    assert diff_dict["PART_B"]["Status"] == "DEL"
    assert diff_dict["PART_B"]["Old Quantity"] == 1
    assert diff_dict["PART_B"]["New Quantity"] == 0
    assert diff_dict["PART_B"]["Diff Quantity"] == -1


def test_cost_revision_summary():
    """新旧BOMのコスト改定要約（内作・購入・全体のコスト差分）をテスト"""
    from src.bom_differ import calculate_cost_revision_summary
    old_clean = load_and_validate_bom(V1_CSV_PATH)
    new_clean = load_and_validate_bom(V2_CSV_PATH)
    
    summary = calculate_cost_revision_summary(old_clean, new_clean)
    
    assert isinstance(summary, dict)
    
    # MANUFACTURED コスト差分
    # 旧: 25300 (A1:9000, A2:4600, B:3200, BASE:8500)
    # 新: 31800 (A1:12000, A2:4600, A3:3200, B:3500, BASE:8500)
    assert summary["MANUFACTURED"]["Old Cost"] == 25300
    assert summary["MANUFACTURED"]["New Cost"] == 31800
    assert summary["MANUFACTURED"]["Diff Cost"] == 6500
    
    # PURCHASED コスト差分
    # 旧: 480 (C: 4 * 120)
    # 新: 600 (C: 4 * 150)
    assert summary["PURCHASED"]["Old Cost"] == 480
    assert summary["PURCHASED"]["New Cost"] == 600
    assert summary["PURCHASED"]["Diff Cost"] == 120
    
    # TOTAL コスト差分
    assert summary["TOTAL"]["Old Cost"] == 25780
    assert summary["TOTAL"]["New Cost"] == 32400
    assert summary["TOTAL"]["Diff Cost"] == 6620
