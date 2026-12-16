from app.ingestion.loader import format_table


def test_table_columns_stay_separate():
    rows = [["Advantages", "Disadvantages"], ["Rewards creators", "High\nprices"]]

    result = format_table(rows)

    assert result == "Advantages: Rewards creators; Disadvantages: High prices"