"""
Base62 encoder/decoder for generating short URL codes from integer IDs.

Character set: 0-9, a-z, A-Z (62 characters)
A 7-character code supports ~3.5 trillion unique URLs (62^7 = 3,521,614,606,208).
"""

CHARSET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE = len(CHARSET)  # 62


def encode(num: int) -> str:
    """
    Encode a positive integer to a Base62 string.

    Args:
        num: Non-negative integer to encode.

    Returns:
        Base62 encoded string.

    Raises:
        ValueError: If num is negative.
    """
    if num < 0:
        raise ValueError("Cannot encode negative numbers.")
    if num == 0:
        return CHARSET[0]

    chars = []
    while num > 0:
        num, remainder = divmod(num, BASE)
        chars.append(CHARSET[remainder])

    return "".join(reversed(chars))


def decode(encoded: str) -> int:
    """
    Decode a Base62 string back to a positive integer.

    Args:
        encoded: Base62 encoded string.

    Returns:
        Decoded integer.

    Raises:
        ValueError: If string contains invalid characters.
    """
    num = 0
    for char in encoded:
        index = CHARSET.find(char)
        if index == -1:
            raise ValueError(f"Invalid Base62 character: '{char}'")
        num = num * BASE + index
    return num
