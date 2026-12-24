"""Stage 1: Encode JavaScript as base64 and wrap it in eval(atob(...))."""
import argparse
import base64
import os
import sys


def js_to_base64(js_code: str) -> str:
    """Encode JavaScript source as a base64 string."""
    return base64.b64encode(js_code.encode("utf-8")).decode("ascii")


def js_to_base64_wrapper(js_code: str) -> str:
    """Encodes JavaScript code into base64 and wraps it for execution.

    atob() decodes to a byte string (Latin-1), so escape() re-encodes the
    bytes and decodeURIComponent() interprets them as UTF-8 again. Without
    this round trip, any non-ASCII character in the payload turns into
    mojibake at runtime.
    """
    encoded_js = js_to_base64(js_code)
    return f'eval(decodeURIComponent(escape(atob("{encoded_js}"))));'


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Convert JavaScript to Base64 and wrap it for execution in HTML."
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="Path to the JavaScript file to encode.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to encode.")

    parser.add_argument('--output', '-o', type=str, help="Output file to write the result to (optional).")

    args = parser.parse_args(argv)

    if args.file:
        if not os.path.isfile(args.file):
            print(f"[-] File not found: {args.file}")
            sys.exit(1)
        with open(args.file, 'r', encoding='utf-8') as f:
            js_code = f.read()
    else:
        js_code = args.code

    output_html = js_to_base64_wrapper(js_code)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as out_file:
            out_file.write(output_html)
        print(f"[+] Output written to {args.output}")
    else:
        print(output_html)


if __name__ == "__main__":
    main()
