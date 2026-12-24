"""Stage 4: Insert random gibberish comments, especially above function definitions."""
import argparse
import random
import re
import string

from jslineguard import safe_boundaries

# Sample dictionary list (can be extended or replaced with a full word list)
dictionary_words = [
    'hello', 'world', 'function', 'variable', 'object', 'string', 'number',
    'array', 'loop', 'code', 'compile', 'script', 'value', 'return', 'define',
    'constant', 'export', 'import', 'debug', 'async', 'await', 'event'
]

FUNCTION_PATTERN = re.compile(
    r'^\s*(function\s+\w+|\w+\s*=\s*function|\w+\s*:\s*function|\w+\s*\(.*\)\s*{)'
)


def generate_random_words(n=15, dict_ratio=0.9, rng=None):
    rng = rng or random
    words = []
    for _ in range(rng.randint(1, n)):
        if rng.random() < dict_ratio and dictionary_words:
            word = rng.choice(dictionary_words)
        else:
            word = ''.join(rng.choices(string.ascii_lowercase, k=rng.randint(4, 8)))
        words.append(word)
    return ' '.join(words)


def add_random_comments_to_js(js_code, probability=0.15, rng=None):
    rng = rng or random
    lines = js_code.split("\n")
    # Only comment at boundaries where a new line cannot change the program:
    # never inside a template literal, string, or block comment.
    boundaries = set(safe_boundaries(js_code))
    output = []

    for k, line in enumerate(lines):
        if k in boundaries and (FUNCTION_PATTERN.search(line)
                                or rng.random() < probability):
            output.append(f"// {generate_random_words(rng=rng)}")
        output.append(line)

    return '\n'.join(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Add random comments to JavaScript code.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="Path to the JavaScript file to process.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to process.")
    parser.add_argument('--output', '-o', type=str, help="Output file to write the result to (optional).")
    parser.add_argument('--probability', '-p', type=float, default=0.15,
                        help="Per-line comment probability (default: 0.15).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed for reproducible output.")

    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        with open(args.file, 'r', encoding='utf-8') as f:
            js_code = f.read()
    else:
        js_code = args.code

    commented_code = add_random_comments_to_js(js_code, probability=args.probability, rng=rng)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(commented_code)
        print(f"Output written to {args.output}")
    else:
        print(commented_code)


if __name__ == "__main__":
    main()
