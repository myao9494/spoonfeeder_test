"""
仕様: BOMバリデータ テストコード (test_validator.py)
用途: 人間が作成した汚いBOM CSVの読み込み、クレンジング、整合性検証機能のテスト。
"""

import os
import pytest
import pandas as pd
from src.bom_validator import load_and_validate_bom

# テストデータのパス
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V1_CSV_PATH = os.path.join(BASE_DIR, "data", "bom_v1_dirty.csv")


def test_validate_clean_bom():
    """汚いBOM V1 CSVが正しくクレンジング・バリデーションされることをテスト"""
    df = load_and_validate_bom(V1_CSV_PATH)
    
    # 戻り値がDataFrameであることを確認
    assert isinstance(df, pd.DataFrame)
    
    # 部品番号の前後の空白が除去されていること
    assert df.loc[0, "Parts no"] == "MAIN_ASSY"
    assert df.loc[1, "Parts no"] == "SUB_ASSY_A"
    assert df.loc[2, "Parts no"] == "PART_A1"
    
    # 全角数字の数量が半角数値に変換されていること
    import numpy as np
    assert df.loc[1, "Quantity"] == 2
    assert isinstance(df.loc[1, "Quantity"], (int, float, np.integer, np.floating))
    
    # 表記揺れのある手配対象がTrue/Falseに統一されていること
    assert df.loc[2, "手配対象"] == True   # 漢数字「〇」がTrueに
    assert df.loc[3, "手配対象"] == False  # 空欄がFalseに
    assert df.loc[4, "手配対象"] == True   # 丸「○」がTrueに
    
    # 階層列のマークが「x」に統一されていること
    assert df.loc[0, "0"] == "x"
    assert pd.isna(df.loc[0, "1"]) or df.loc[0, "1"] == ""
    assert df.loc[3, "2"] == "x"  # 大文字「X」が小文字「x」に
    
    # 単価（Cost）の前後の空白がトリムされ数値になっていること
    assert df.loc[0, "Cost"] == 0
    assert df.loc[4, "Cost"] == 3200

    # 部品区分（Type）が正規化されていること
    assert df.loc[0, "Type"] == "ASSY"
    assert df.loc[1, "Type"] == "ASSY"
    assert df.loc[2, "Type"] == "MANUFACTURED"
    assert df.loc[5, "Type"] == "PURCHASED"


def test_validate_invalid_indent(tmp_path):
    """階層インデントが不正（複数マーク、またはマークなし）な場合にエラーになることをテスト"""
    # 複数マークがある不正なデータ
    invalid_csv_1 = tmp_path / "invalid_1.csv"
    invalid_csv_1.write_text(
        "Parts no,0,1,2,Quantity,Material,Description_JA,Designer,Cost,手配対象,Type\n"
        "MAIN_ASSY,x,x,,1,,メインアセンブリ,Tanaka,0,,ASSY\n",
        encoding="utf-8"
    )
    with pytest.raises(ValueError) as excinfo:
        load_and_validate_bom(str(invalid_csv_1))
    assert "階層マークが重複" in str(excinfo.value)

    # マークがない不正なデータ
    invalid_csv_2 = tmp_path / "invalid_2.csv"
    invalid_csv_2.write_text(
        "Parts no,0,1,2,Quantity,Material,Description_JA,Designer,Cost,手配対象,Type\n"
        "MAIN_ASSY,,,,1,,メインアセンブリ,Tanaka,0,,ASSY\n",
        encoding="utf-8"
    )
    with pytest.raises(ValueError) as excinfo:
        load_and_validate_bom(str(invalid_csv_2))
    assert "階層マークがありません" in str(excinfo.value)


def test_validate_invalid_parent(tmp_path):
    """親子関係の不整合（親アセンブリがないのにレベル2の部品があるなど）を検出することをテスト"""
    # レベル0の前にレベル1がある不正なデータ
    invalid_csv = tmp_path / "invalid_parent.csv"
    invalid_csv.write_text(
        "Parts no,0,1,2,Quantity,Material,Description_JA,Designer,Cost,手配対象,Type\n"
        "SUB_ASSY_A,,x,,2,,サブアセンブリA,Sato,0,,ASSY\n"  # 最初にレベル1が来ている
        "PART_A1,,,x,3,SUS304,プレートA1,Sato,1500,◯,MANUFACTURED\n",
        encoding="utf-8"
    )
    with pytest.raises(ValueError) as excinfo:
        load_and_validate_bom(str(invalid_csv))
    assert "不正な階層構造" in str(excinfo.value)


def test_validate_invalid_type(tmp_path):
    """部品区分（Type）が不正な場合にエラーになることをテスト"""
    invalid_csv = tmp_path / "invalid_type.csv"
    invalid_csv.write_text(
        "Parts no,0,1,2,Quantity,Material,Description_JA,Designer,Cost,手配対象,Type\n"
        "MAIN_ASSY,x,,,1,,メインアセンブリ,Tanaka,0,,INVALID_TYPE\n",
        encoding="utf-8"
    )
    with pytest.raises(ValueError) as excinfo:
        load_and_validate_bom(str(invalid_csv))
    assert "無効な部品区分" in str(excinfo.value)
