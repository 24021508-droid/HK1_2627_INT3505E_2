import argparse
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import urlopen


def send(path):
    try:
        with urlopen(f"http://127.0.0.1:8003/api/books{path}", timeout=5) as response:
            response.read()
    except HTTPError as error:
        if error.code != 503 or path != "/error":
            raise
        error.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--alert", action="store_true", help="Generate 25% HTTP 503 responses")
    args = parser.parse_args()
    start = monotonic()
    with ThreadPoolExecutor(max_workers=8) as pool:
        while (elapsed := monotonic() - start) < args.seconds:
            cycle = int(elapsed / 15) % 3
            paths = [""] * (4 + cycle) + ["/slow"] * cycle
            if args.alert:
                paths = ["", "", "/slow", "/error"]
            elif cycle == 2:
                paths.append("/error")
            list(pool.map(send, paths))
            sleep(max(0, 1 - (monotonic() - start - elapsed)))
