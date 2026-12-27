"""Stable identifier helpers for document tables, rows, and cells."""


def pdf_table_ids(doc_id: str, page_number: int, table_index: int) -> tuple[str, str]:
    table_id = f"{doc_id}_p{page_number}_t{table_index}"
    return table_id, table_id


def row_id(table_id: str, row_index: int) -> str:
    return f"{table_id}_r{row_index}"


def cell_id(table_id: str, row_index: int, column_index: int) -> str:
    return f"{table_id}_r{row_index}_c{column_index}"


def column_id(table_id: str, column_index: int) -> str:
    return f"{table_id}_c{column_index}"
