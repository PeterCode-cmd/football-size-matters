"""Command-line entry point.

    python -m footsize all          # download -> build -> analyse -> figures -> dashboard
    python -m footsize download     # fetch raw data (cached)
    python -m footsize build        # DuckDB warehouse + CSV extracts
    python -m footsize analyze      # statistics, figures, dashboard
"""

from __future__ import annotations

import argparse
import logging
import warnings


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="footsize", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["download", "build", "analyze", "all"])
    parser.add_argument("--force", action="store_true", help="re-download raw data")
    parser.add_argument("--transfermarkt", action="store_true",
                        help="also download the Transfermarkt bundle for the talent layer (large)")
    parser.add_argument("--repo", default="YOUR-USERNAME/football-size-matters",
                        help="GitHub owner/repo shown in the dashboard footer")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s  %(message)s", datefmt="%H:%M:%S")
    warnings.filterwarnings("ignore", category=FutureWarning)

    from . import analysis, dashboard, deepdive, ingest, pipeline, plots, talent

    if args.step in ("download", "all"):
        ingest.download_all(force=args.force)
        if args.transfermarkt:
            try:
                ingest.download_transfermarkt(force=args.force)
            except Exception as exc:  # optional layer: keep the core pipeline running
                logging.getLogger("footsize").warning(
                    "Transfermarkt download failed (%s); building without the talent layer", exc)
    if args.step in ("build", "all"):
        con = pipeline.build()
        pipeline.export(con)
        con.close()
    if args.step in ("analyze", "all"):
        out = analysis.run()
        plots.make_all(out)
        tal = talent.run()
        if tal:
            plots.make_talent(tal)
            deep = deepdive.run()
            if deep:
                plots.make_deepdive(deep)
        dashboard.build(args.repo)


if __name__ == "__main__":
    main()
