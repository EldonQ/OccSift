from __future__ import annotations

import xml.etree.ElementTree as ET

from occsift.parsers.table_xml import expanded_rows


def test_table_rows_expand_rowspan_and_preserve_inline_tails() -> None:
    root = ET.fromstring(
        """
        <table-wrap>
          <label>Table 1</label>
          <table>
            <tr><td rowspan="2">Tribe</td><td><i>Genus</i><i>species</i></td></tr>
            <tr><td><i>Other</i> <i>taxon</i>, author</td></tr>
          </table>
        </table-wrap>
        """
    )
    rows = expanded_rows(root)
    assert rows[0] == ["Tribe", "Genus species"]
    assert rows[1] == ["Tribe", "Other taxon , author"]
