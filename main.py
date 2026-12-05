import argparse
from pathlib import Path

from speed_measurements import collect
from weather_data import download_weather


def main():
    parser = argparse.ArgumentParser(description="Лабораторна робота №5: відкриті дані та Pandas")
    parser.add_argument("command", choices=["collect", "weather", "gapminder", "analyze"])
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent / "data")
    parser.add_argument("--count", type=int, default=5)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("count must be positive")
    if args.command == "collect":
        collect(args.data_dir, count=args.count)
    elif args.command == "weather":
        download_weather(args.data_dir)
    elif args.command == "gapminder":
        from gapminder_data import download_gapminder

        download_gapminder(args.data_dir)
    else:
        from analysis import analyze

        analyze(args.data_dir, Path(__file__).parent / "results")


if __name__ == "__main__":
    main()
