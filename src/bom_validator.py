"""
仕様: BOMバリデータの実装 (bom_validator.py)
用途: pandasを用いて人間が作成した汚いBOM CSVを読み込み、不要な空白や表記揺れのクレンジング、
      および親子階層の整合性を検証する。
"""

import unicodedata
import pandas as pd


def _normalize_string(val):
    """文字列の前後の空白を除去し、NoneやNaNを空文字列にする"""
    if pd.isna(val):
        return ""
    val_str = str(val).strip()
    # 全角スペースも考慮してトリム
    val_str = val_str.strip("　")
    return val_str


def _normalize_number(val, default=0):
    """全角数字を半角数字に変換し、数値型にする"""
    if pd.isna(val) or str(val).strip() == "":
        return default
    val_str = str(val).strip().strip("　")
    # 全角英数字を半角に正規化
    normalized = unicodedata.normalize("NFKC", val_str)
    try:
        if "." in normalized:
            return float(normalized)
        return int(normalized)
    except ValueError as e:
        raise ValueError(f"数値に変換できない文字が含まれています: '{val}'") from e


def load_and_validate_bom(filepath: str) -> pd.DataFrame:
    """汚いBOM CSVを読み込み、バリデーションとクレンジングを実行する"""
    # 1. CSVの読み込み（コメント行を無視）
    try:
        df = pd.read_csv(filepath, comment="#")
    except Exception as e:
        raise ValueError(f"CSVファイルの読み込みに失敗しました: {e}") from e

    # 2. 列名の不要な空白を除去
    df.columns = df.columns.str.strip()

    # 必須列の存在確認
    required_cols = ["Parts no", "0", "1", "2", "Quantity", "Cost", "手配対象", "Type"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"必須列 '{col}' がCSVに含まれていません。")

    # 3. 各種データのクレンジングとバリデーション
    # 文字列項目のクレンジング
    df["Parts no"] = df["Parts no"].apply(_normalize_string)
    df["Material"] = df["Material"].apply(_normalize_string) if "Material" in df.columns else ""
    df["Description_JA"] = df["Description_JA"].apply(_normalize_string) if "Description_JA" in df.columns else ""
    df["Designer"] = df["Designer"].apply(_normalize_string) if "Designer" in df.columns else ""
    df["Type"] = df["Type"].apply(lambda v: _normalize_string(v).upper())

    # 有効な部品区分のチェック
    valid_types = ["ASSY", "MANUFACTURED", "PURCHASED"]
    invalid_rows = df[~df["Type"].isin(valid_types)]
    if not invalid_rows.empty:
        raise ValueError(f"無効な部品区分 (Type) が含まれています: '{invalid_rows.iloc[0]['Type']}'")

    # 空白だらけの部品番号はエラー
    if (df["Parts no"] == "").any():
        raise ValueError("空の部品番号 (Parts no) が含まれています。")

    # 数量・コストの正規化
    df["Quantity"] = df["Quantity"].apply(lambda v: _normalize_number(v, default=1))
    df["Cost"] = df["Cost"].apply(lambda v: _normalize_number(v, default=0))

    # 手配対象の判定（◯, ○, 〇, o, O などをTrueとする）
    def parse_order_target(val):
        s = _normalize_string(val)
        return s in ["◯", "○", "〇", "o", "O"]

    df["手配対象"] = df["手配対象"].apply(parse_order_target)

    # 4. 階層列（0, 1, 2）の検証
    levels = ["0", "1", "2"]
    
    # 各レベル列の値のクレンジング（空値のトリム）
    for lv in levels:
        df[lv] = df[lv].apply(_normalize_string)

    row_levels = []  # 各行の解決された階層レベルを保持

    for idx, row in df.iterrows():
        # 各行について、0, 1, 2 列の中で非空のマークが入っている数をカウント
        marks = {lv: row[lv] for lv in levels if row[lv] != ""}
        
        if len(marks) == 0:
            raise ValueError(f"行 {idx}: 階層マークがありません。")
        elif len(marks) > 1:
            raise ValueError(f"行 {idx}: 階層マークが重複しています。 ({list(marks.keys())})")

        # 唯一のマークされたレベルを取得
        resolved_lv_str = list(marks.keys())[0]
        mark_val = marks[resolved_lv_str]
        
        # マークは「x」または「X」など、人間が書く任意の非空文字を許容するが、「x」に正規化
        if mark_val.lower() != "x" and mark_val != "":
            # x以外の文字でも、1つだけマークがあればxとみなす
            pass
            
        # DataFrameの該当セルを「x」に、それ以外を空文字列に正規化
        for lv in levels:
            df.at[idx, lv] = "x" if lv == resolved_lv_str else ""

        row_levels.append(int(resolved_lv_str))

    # 5. 親子階層の整合性検証
    # ルール1: 最初の行のレベルは必ず 0 でなければならない
    if len(row_levels) > 0 and row_levels[0] != 0:
        raise ValueError("不正な階層構造: 最初の行のレベルは 0 でなければなりません。")

    # ルール2: レベルの増加は最大 +1 まで（レベル 0 からいきなりレベル 2 には飛べない）
    current_level = 0
    for idx, lv in enumerate(row_levels):
        if idx == 0:
            current_level = lv
            continue
        
        if lv > current_level + 1:
            raise ValueError(
                f"不正な階層構造 (行 {idx}): レベル {current_level} から レベル {lv} へのジャンプは許可されていません。"
            )
        current_level = lv

    return df
