"""Embed the final obfuscated JS into the HTML test-page template."""
import argparse
import re

PLACEHOLDER = "// ThisIsAPlaceholder438u24iu3riujas70983274028734"

# A raw "</script>" inside the embedded code would end the script element
# early. "<\/script>" is the same character sequence at runtime (the escape is
# valid inside strings, comments, and regex literals) but inert in HTML.
SCRIPT_CLOSE_RE = re.compile(r"</script", re.IGNORECASE)


def build_html(template: str, replacement: str, placeholder: str = PLACEHOLDER) -> str:
    """Return the template with the placeholder swapped for the script."""
    if placeholder not in template:
        raise ValueError(f"Placeholder not found in template: {placeholder!r}")
    safe = SCRIPT_CLOSE_RE.sub("<\\/script", replacement)
    return template.replace(placeholder, safe)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Embed a JS file into the HTML template.")
    parser.add_argument('--template', '-t', type=str, default='template.html',
                        help="HTML template containing the placeholder (default: template.html).")
    parser.add_argument('--replacement', '-r', type=str, default='replacement.js',
                        help="JavaScript file to embed (default: replacement.js).")
    parser.add_argument('--output', '-o', type=str, default=None,
                        help="Output HTML file (default: stdout).")
    args = parser.parse_args(argv)

    with open(args.template, 'r', encoding='utf-8') as f:
        template = f.read()
    with open(args.replacement, 'r', encoding='utf-8') as f:
        replacement = f.read()

    html = build_html(template, replacement)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"[+] HTML written to {args.output}")
    else:
        print(html)


if __name__ == "__main__":
    main()
