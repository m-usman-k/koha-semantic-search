"""Build and validate the 36 unseen Assignment 4 test cases (data/test_set_a4.json)."""

import json
from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent

TEST_CASES = [
    # --- 18 COMMON CASES (9 conceptual / vocabulary mismatch + 9 known-item titles) ---
    {
        "id": "A4-01",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "history and evolution of decimal book shelving schemes since 1876",
        "relevant_ids": [1, 16],
        "is_off_topic": False,
        "rationale": "Record 1 covers history of Dewey Decimal Classification from 1876; Record 16 covers Library of Congress classification transition.",
    },
    {
        "id": "A4-02",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "teaching library students how to write document summaries beyond basic rules",
        "relevant_ids": [6],
        "is_off_topic": False,
        "rationale": "Record 6 ('Abstracting Concepts and Methods') discusses graduate library school study of abstracting beyond how-to-do-it.",
    },
    {
        "id": "A4-03",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "architectural floor plans and building design for university libraries",
        "relevant_ids": [7],
        "is_off_topic": False,
        "rationale": "Record 7 ('Academic Library Buildings A Guide to Architectural Issues and Solutions').",
    },
    {
        "id": "A4-04",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "how engineers and scientists share technical knowledge inside research labs",
        "relevant_ids": [15],
        "is_off_topic": False,
        "rationale": "Record 15 ('Information Flow in Research and Development Laboratories') examines technical communication patterns in R&D labs.",
    },
    {
        "id": "A4-05",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "automated alerts that notify researchers when new papers match their interests",
        "relevant_ids": [18, 49, 507],
        "is_off_topic": False,
        "rationale": "Records 18, 49, and 507 cover Selective Dissemination of Information (SDI) and adaptive computer dissemination.",
    },
    {
        "id": "A4-06",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "checking how many books are lost or missing from library shelves",
        "relevant_ids": [23],
        "is_off_topic": False,
        "rationale": "Record 23 ('Pilot Inventory of Library Holdings') addresses library staff uncertainty over missing holdings.",
    },
    {
        "id": "A4-07",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "why people disagree when judging whether a search result matches a query",
        "relevant_ids": [42, 43, 58],
        "is_off_topic": False,
        "rationale": "Records 42, 43, and 58 examine the notion of relevance, consistency of human relevance judgments, and relevance disagreements.",
    },
    {
        "id": "A4-08",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "deciding which infrequently borrowed books to remove from stacks or buy duplicates",
        "relevant_ids": [46],
        "is_off_topic": False,
        "rationale": "Record 46 ('A Quantitative Measure of User Circulation Requirements and Its Possible Effect on Stack Thinning and Multiple Copy Determination').",
    },
    {
        "id": "A4-09",
        "category": "common",
        "subtype": "conceptual_mismatch",
        "query": "building controlled vocabulary lists for computerized text retrieval",
        "relevant_ids": [501, 504],
        "is_off_topic": False,
        "rationale": "Records 501 and 504 cover compilation and maintenance of structured thesauri for computer retrieval systems.",
    },
    {
        "id": "A4-10",
        "category": "common",
        "subtype": "known_item",
        "query": "Use Made of Technical Libraries",
        "relevant_ids": [2],
        "is_off_topic": False,
        "rationale": "Exact title of Record 2.",
    },
    {
        "id": "A4-11",
        "category": "common",
        "subtype": "known_item",
        "query": "The Acquisition of Library Materials",
        "relevant_ids": [11],
        "is_off_topic": False,
        "rationale": "Exact title of Record 11.",
    },
    {
        "id": "A4-12",
        "category": "common",
        "subtype": "known_item",
        "query": "Selective Dissemination of Information",
        "relevant_ids": [18],
        "is_off_topic": False,
        "rationale": "Exact title of Record 18.",
    },
    {
        "id": "A4-13",
        "category": "common",
        "subtype": "known_item",
        "query": "Indexing and Abstracting by Association",
        "relevant_ids": [26],
        "is_off_topic": False,
        "rationale": "Exact title of Record 26.",
    },
    {
        "id": "A4-14",
        "category": "common",
        "subtype": "known_item",
        "query": "An Experiment in Automatic Indexing",
        "relevant_ids": [51],
        "is_off_topic": False,
        "rationale": "Exact title of Record 51.",
    },
    {
        "id": "A4-15",
        "category": "common",
        "subtype": "known_item",
        "query": "Computer-Produced Micro-Library Catalog",
        "relevant_ids": [56],
        "is_off_topic": False,
        "rationale": "Exact title of Record 56.",
    },
    {
        "id": "A4-16",
        "category": "common",
        "subtype": "known_item",
        "query": "Information Science: What Is It?",
        "relevant_ids": [60],
        "is_off_topic": False,
        "rationale": "Exact title of Record 60.",
    },
    {
        "id": "A4-17",
        "category": "common",
        "subtype": "known_item",
        "query": "Information-Seeking Behavior of Catalog Users",
        "relevant_ids": [502],
        "is_off_topic": False,
        "rationale": "Exact title of Record 502.",
    },
    {
        "id": "A4-18",
        "category": "common",
        "subtype": "known_item",
        "query": "The Use of Hierarchic Clustering in Information Retrieval",
        "relevant_ids": [509],
        "is_off_topic": False,
        "rationale": "Exact title of Record 509.",
    },

    # --- 12 RARE CASES (niche concepts or specific rare works) ---
    {
        "id": "A4-19",
        "category": "rare",
        "subtype": "niche_concept",
        "query": "simulating several years of large information system cost and operations",
        "relevant_ids": [27],
        "is_off_topic": False,
        "rationale": "Record 27 specifically simulates multi-year large information system cost analysis.",
    },
    {
        "id": "A4-20",
        "category": "rare",
        "subtype": "niche_concept",
        "query": "reducing bibliographic file storage size using modified run-length coding",
        "relevant_ids": [521],
        "is_off_topic": False,
        "rationale": "Record 521 ('Compression of Bibliographic Files Using an Adaptation of Run-Length Coding').",
    },
    {
        "id": "A4-21",
        "category": "rare",
        "subtype": "niche_concept",
        "query": "zero-one linear programming model for choosing which journals a library should buy",
        "relevant_ids": [515],
        "is_off_topic": False,
        "rationale": "Record 515 models journal selection as a zero-one linear programming problem.",
    },
    {
        "id": "A4-22",
        "category": "rare",
        "subtype": "niche_concept",
        "query": "evaluating the EARS epilepsy abstracts online natural language search system",
        "relevant_ids": [514],
        "is_off_topic": False,
        "rationale": "Record 514 evaluates EARS (Epilepsy Abstracts Retrieval System).",
    },
    {
        "id": "A4-23",
        "category": "rare",
        "subtype": "niche_concept",
        "query": "combining microform storage and remote computer terminals for retrospective search",
        "relevant_ids": [529],
        "is_off_topic": False,
        "rationale": "Record 529 describes a remote-terminal retrospective search facility using microform and computer storage.",
    },
    {
        "id": "A4-24",
        "category": "rare",
        "subtype": "niche_concept",
        "query": "comparing 334 Physical Review papers using bibliographic coupling and subject indexing",
        "relevant_ids": [50],
        "is_off_topic": False,
        "rationale": "Record 50 compares 334 papers in Volume 112 of Physical Review.",
    },
    {
        "id": "A4-25",
        "category": "rare",
        "subtype": "rare_known_item",
        "query": "Bradford's Law and the Keenan-Atherton Data",
        "relevant_ids": [55],
        "is_off_topic": False,
        "rationale": "Exact title of Record 55.",
    },
    {
        "id": "A4-26",
        "category": "rare",
        "subtype": "rare_known_item",
        "query": "The Age of Jewett: Charles Coffin Jewett and American Librarianship 1841-1868",
        "relevant_ids": [20],
        "is_off_topic": False,
        "rationale": "Exact title of Record 20.",
    },
    {
        "id": "A4-27",
        "category": "rare",
        "subtype": "rare_known_item",
        "query": "The Norms of Citation Behavior: Prolegomena to the Footnote",
        "relevant_ids": [48],
        "is_off_topic": False,
        "rationale": "Exact title of Record 48.",
    },
    {
        "id": "A4-28",
        "category": "rare",
        "subtype": "rare_known_item",
        "query": "Customized User Services via Interactions with LEADERMART",
        "relevant_ids": [528],
        "is_off_topic": False,
        "rationale": "Exact title of Record 528.",
    },
    {
        "id": "A4-29",
        "category": "rare",
        "subtype": "rare_known_item",
        "query": "A Bayesian Approach to Interactive Retrieval",
        "relevant_ids": [518],
        "is_off_topic": False,
        "rationale": "Exact title of Record 518.",
    },
    {
        "id": "A4-30",
        "category": "rare",
        "subtype": "rare_known_item",
        "query": "CA Condensates as a Retrospective Search Tool A Commentary",
        "relevant_ids": [520],
        "is_off_topic": False,
        "rationale": "Exact title of Record 520.",
    },

    # --- 6 DIFFICULT / MISLEADING CASES ---
    {
        "id": "A4-31",
        "category": "difficult",
        "subtype": "misspelled_title",
        "query": "Acquisiton of Librray Materals",
        "relevant_ids": [11],
        "is_off_topic": False,
        "rationale": "Misspelled variant of Record 11 ('The Acquisition of Library Materials').",
    },
    {
        "id": "A4-32",
        "category": "difficult",
        "subtype": "misspelled_title",
        "query": "Selectve Disseminaton of Informaton",
        "relevant_ids": [18],
        "is_off_topic": False,
        "rationale": "Misspelled variant of Record 18 ('Selective Dissemination of Information').",
    },
    {
        "id": "A4-33",
        "category": "difficult",
        "subtype": "negation_constraint",
        "query": "training librarians without focusing only on mechanical how-to-do-it abstracting steps",
        "relevant_ids": [6],
        "is_off_topic": False,
        "rationale": "Record 6 explicitly argues graduate study of abstracting should be more than a how-to-do-it course.",
    },
    {
        "id": "A4-34",
        "category": "difficult",
        "subtype": "negation_constraint",
        "query": "why the Keenan-Atherton journal dataset fails to obey Bradford's scattering law",
        "relevant_ids": [55],
        "is_off_topic": False,
        "rationale": "Record 55 states: 'Bradford's methods are applied to the Keenan-Atherton data. The results do not fit Bradford's Law.'",
    },
    {
        "id": "A4-35",
        "category": "difficult",
        "subtype": "ambiguous_short_title",
        "query": "Two Kinds of Power",
        "relevant_ids": [3],
        "is_off_topic": False,
        "rationale": "Short ambiguous title prefix of Record 3 ('Two Kinds of Power An Essay on Bibliographic Control').",
    },
    {
        "id": "A4-36",
        "category": "difficult",
        "subtype": "off_topic",
        "query": "how to bake sourdough bread with starter and oven steam",
        "relevant_ids": [],
        "is_off_topic": True,
        "rationale": "Completely outside library/information science; AI confidence must stay below 0.39 and trigger safe low-confidence/fallback handling.",
    },
]


def main() -> None:
    con = sqlite3.connect(str(BASE_DIR / "data" / "koha_cisi.db"))
    known = {int(r[0]) for r in con.execute("SELECT biblionumber FROM biblio").fetchall()}
    con.close()

    # Check CISI.QRY to verify zero overlap with Assignment 3 queries
    qry_path = BASE_DIR / "data" / "cisi" / "CISI.QRY"
    cisi_qrys = set()
    if qry_path.exists():
        cisi_qrys = {line.strip().lower() for line in qry_path.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()}

    for tc in TEST_CASES:
        for bib in tc["relevant_ids"]:
            assert bib in known, f"Unknown biblionumber {bib} in {tc['id']}"
        assert tc["query"].strip().lower() not in cisi_qrys, f"Overlap with CISI.QRY in {tc['id']}"

    out_path = BASE_DIR / "data" / "test_set_a4.json"
    out_path.write_text(json.dumps(TEST_CASES, indent=2), encoding="utf-8")
    counts = {}
    for tc in TEST_CASES:
        counts[tc["category"]] = counts.get(tc["category"], 0) + 1
    print(f"Saved {len(TEST_CASES)} verified test cases to {out_path}: {counts}")


if __name__ == "__main__":
    main()
