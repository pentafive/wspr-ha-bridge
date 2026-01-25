# Contributing to WSPR HA Bridge

Thank you for your interest in contributing to WSPR HA Bridge!

## How to Contribute

### Reporting Bugs

1. Check existing issues to avoid duplicates
2. Use the bug report template
3. Include:
   - Home Assistant version
   - Integration version
   - Deployment method (HACS or Docker)
   - Steps to reproduce
   - Expected vs actual behavior

### Feature Requests

1. Check existing feature requests
2. Use the feature request template
3. Describe the use case and benefit

### Pull Requests

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Run linting: `ruff check .`
5. Test with Home Assistant
6. Commit with descriptive messages
7. Push to your fork
8. Open a Pull Request

### Development Setup

```bash
# Clone
git clone https://github.com/pentafive/wspr-ha-bridge.git
cd wspr-ha-bridge

# Install dev dependencies
pip install ruff

# Run linting
ruff check .
```

### Code Style

- Follow PEP 8
- Use type hints
- Add docstrings for public functions
- Keep line length under 100 characters

## License

By contributing, you agree that your contributions will be licensed under the Apache 2.0 License.
