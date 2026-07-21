import argparse
import json
import sys

from . import (config, discover, engagement, instagram, offer, portrait,
               report, sheets)

BASE_JSON = config.OUT / "base_profiles.json"
PORTRAIT_JSON = config.OUT / "portrait.json"
PORTRAIT_MD = config.OUT / "portrait.md"
CANDIDATES_JSON = config.OUT / "candidates.json"
RESULTS_MD = config.OUT / "results.md"
OFFERS_JSON = config.OUT / "offers.json"


def _require(path, hint):
    if not path.exists():
        sys.exit(f"нет {path.name}: сначала запусти `{hint}`")
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_base(args):
    if not config.SHEET_URL:
        sys.exit("SHEET_URL не задан: скопируй .env.example в .env")
    handles = sheets.fetch_handles(config.SHEET_URL)
    print(f"[sheet] {len(handles)} профилей в базе")
    found, missing = instagram.fetch_profiles(handles)
    report.save_json(BASE_JSON, {"profiles": found, "unavailable": missing})
    print(f"[base] живых {len(found)}, недоступных {len(missing)} -> {BASE_JSON}")
    for item in missing:
        print(f"  недоступен: @{item['handle']} ({item.get('reason')})")


def cmd_portrait(args):
    base = _require(BASE_JSON, "python -m scout base")
    result = portrait.build(base["profiles"], engine=args.engine)
    report.save_json(PORTRAIT_JSON, result)
    PORTRAIT_MD.write_text(report.portrait_md(result), encoding="utf-8")
    print(f"[portrait] -> {PORTRAIT_MD}")
    print(result.get("summary", ""))


def cmd_discover(args):
    base = _require(BASE_JSON, "python -m scout base")
    profile = _require(PORTRAIT_JSON, "python -m scout portrait")
    known = [p["handle"] for p in base["profiles"]] + [
        p["handle"] for p in base["unavailable"]
    ]
    handles = discover.collect_handles(profile["search_queries"], known,
                                       limit=args.pool)
    if not handles:
        sys.exit("поиск ничего не вернул — проверь сеть или запросы в портрете")
    kept, rejected = discover.verify(handles, profile["stats"])
    if not kept:
        sys.exit("ни один кандидат не прошёл верификацию")
    scored = discover.score(kept, profile, engine=args.engine)
    report.save_json(CANDIDATES_JSON, {"scored": scored, "rejected": rejected})
    print(f"[discover] {len(scored)} проверенных кандидатов -> {CANDIDATES_JSON}")
    for candidate in scored[:10]:
        print(f"  {candidate.get('score', '?'):>3} @{candidate['handle']} "
              f"({candidate['followers']}) {candidate.get('verdict', '')}")


def cmd_offers(args):
    data = _require(CANDIDATES_JSON, "python -m scout discover")
    shortlist = [c for c in data["scored"]
                 if c.get("verdict") != "reject"][:args.top]
    if not shortlist:
        sys.exit("после скоринга не осталось подходящих кандидатов")
    base = _require(BASE_JSON, "python -m scout base")
    bench = engagement.benchmark(base["profiles"])
    shortlist = engagement.attach(shortlist, bench=bench)
    template = engagement.write_template(shortlist)
    measured = sum(1 for c in shortlist if c.get("er_measured") is not None)
    print(f"[er] измерено вручную: {measured}/{len(shortlist)}; "
          f"эталонных профилей с ER: {len(bench)}; заготовка: {template}")
    offers = offer.write_all(shortlist, engine=args.engine)
    report.save_json(OFFERS_JSON, offers)
    rejected = data["rejected"] + [c for c in data["scored"]
                                   if c.get("verdict") == "reject"]
    RESULTS_MD.write_text(
        report.results_md(shortlist, offers, rejected), encoding="utf-8"
    )
    print(f"[offers] {len(offers)} офферов -> {RESULTS_MD}")


def cmd_run(args):
    cmd_base(args)
    cmd_portrait(args)
    cmd_discover(args)
    cmd_offers(args)


def main(argv=None):
    # Shared flags live on a parent parser so they work on either side of the
    # subcommand: `scout --top 5 offers` and `scout offers --top 5` both run.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--engine", default=None, help="codex | claude")
    common.add_argument("--top", type=int, default=5,
                        help="сколько кандидатов дойдёт до офферов")
    common.add_argument("--pool", type=int, default=40,
                        help="сколько найденных хендлов отправить на верификацию")

    parser = argparse.ArgumentParser(
        prog="scout",
        parents=[common],
        description="Поиск блогеров для бартера по эталонной базе",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name, handler, help_text in [
        ("base", cmd_base, "загрузить таблицу и обогатить профили базы"),
        ("portrait", cmd_portrait, "собрать портрет идеального блогера"),
        ("discover", cmd_discover, "найти и проверить новых кандидатов"),
        ("offers", cmd_offers, "написать персональные офферы"),
        ("run", cmd_run, "весь цикл целиком"),
    ]:
        sub.add_parser(name, help=help_text, parents=[common]).set_defaults(
            func=handler
        )
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
