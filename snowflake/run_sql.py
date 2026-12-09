"""Run a .sql file statement by statement (splits on ';' at line end, keeps $$ blocks whole)."""

from __future__ import annotations

import re
import sys

from conn import session


def statements(text: str):
    text = re.sub(r"^\s*--.*$", "", text, flags=re.M)
    buf, in_dollar = [], False
    for line in text.splitlines():
        if line.count("$$") % 2:
            in_dollar = not in_dollar
        buf.append(line)
        if not in_dollar and line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip()
            if stmt.strip(";").strip():
                yield stmt.rstrip(";") if "$$" not in stmt else stmt.rstrip(";")
            buf = []


if __name__ == "__main__":
    admin = "--admin" in sys.argv
    s = session() if admin else session(role="BRC_ROLE", warehouse="BRC_WH", database="BRC")
    user = s.sql("select current_user()").collect()[0][0]
    for st in statements(open(sys.argv[1]).read().replace("<<USER>>", '"' + user + '"')):
        print(">>", st.splitlines()[0][:90])
        try:
            s.sql(st).collect()
        except Exception as e:  # noqa: BLE001
            print("   ERROR:", str(e).splitlines()[0][:200])
