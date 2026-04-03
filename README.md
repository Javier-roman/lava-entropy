# LAVA_ENTROPY — Physical Entropy Extractor

Python script that captures frames from a webcam pointed at a lava lamp, extracts entropy from the chaotic fluid movement, and writes high-quality random bytes to a file for cryptographic use.

## How It Works

1. Captures video frames from a webcam
2. Calculates absolute difference between consecutive frames
3. Applies a threshold to isolate real movement pixels (filters static noise)
4. Accumulates pixel difference values as entropy bytes
5. Validates Shannon entropy (minimum 6.5 bits/byte)
6. Writes to output file atomically (via `.tmp` + rename)
7. Writes a `.meta` sidecar JSON with frame count and byte count

The lava lamp's chaotic, non-deterministic fluid motion produces high-quality physical entropy.

## Requirements

```bash
pip install opencv-python numpy
```

## Usage

```bash
# List available cameras
python entropy.py --list-cameras

# Capture one batch and exit
python entropy.py --once

# Run test with stats
python entropy.py --test

# Continuous mode (generates a batch every 5 minutes)
python entropy.py

# Use a specific camera index
python entropy.py --camera 1
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `LAVA_ENTROPY_OUTPUT` | `storage\lava\entropy.txt` | Output file path |
| `CAMERA_INDEX` | 0 | Webcam index |
| `TARGET_FRAMES` | 150 | Frames per batch |
| `MIN_BYTES` | 512 | Minimum entropy bytes required |
| `MIN_SHANNON` | 6.5 | Minimum Shannon entropy (bits/byte) |
| `INTERVAL_SECS` | 300 | Seconds between batches (continuous mode) |

Set the output path via environment variable:

```bash
# Linux/macOS
export LAVA_ENTROPY_OUTPUT=/path/to/storage/lava/entropy.txt

# Windows
set LAVA_ENTROPY_OUTPUT=C:\path\to\storage\lava\entropy.txt
```

## Test Without Camera

Use `entropy_test_fake.py` to generate cryptographically secure fake entropy (uses OS CSPRNG) for testing downstream systems without a physical lava lamp:

```bash
python entropy_test_fake.py
```

## Shannon Entropy

The script validates that collected bytes meet a minimum Shannon entropy threshold:
- **≥ 6.5 bits/byte** → File is written (high quality)
- **< 6.5 bits/byte** → File is NOT written (lamp may be cold/static)

## License

MIT
