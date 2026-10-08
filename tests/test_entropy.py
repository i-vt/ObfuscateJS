"""Unit tests for entropy.py."""
import math

import pytest

from entropy import file_entropy, shannon_entropy


class TestShannonEntropy:
    def test_empty_input(self):
        assert shannon_entropy(b"") == 0.0

    def test_single_repeated_byte_is_zero(self):
        assert shannon_entropy(b"\x00" * 1000) == 0.0

    def test_uniform_distribution_is_eight_bits(self):
        assert shannon_entropy(bytes(range(256))) == pytest.approx(8.0)

    def test_two_equiprobable_bytes_is_one_bit(self):
        data = b"\x00\x01" * 500
        assert shannon_entropy(data) == pytest.approx(1.0)

    def test_matches_manual_calculation(self):
        data = b"aaab"  # p(a)=3/4, p(b)=1/4
        expected = -(0.75 * math.log2(0.75) + 0.25 * math.log2(0.25))
        assert shannon_entropy(data) == pytest.approx(expected)


class TestFileEntropy:
    def test_file_entropy_matches_bytes(self, tmp_path):
        path = tmp_path / "data.bin"
        path.write_bytes(b"hello obfuscation" * 100)
        assert file_entropy(str(path)) == pytest.approx(
            shannon_entropy(b"hello obfuscation" * 100))
