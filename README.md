# Scarlett Plugins

Verified plugins for [Scarlett](https://github.com/MahanBiabani/Scarlett).

## Install

Install plugins using the `scarlett-cli` tool provided in the Scarlett repository.

### Prerequisites

Ensure you have activated the Scarlett virtual environment (`Scarlett_env`) in your terminal before running the CLI.

### Usage

```bash
scarlett-cli install <source> [flags]
```

#### Sources:
- **Verified Plugin Name**: `scarlett-cli install <plugin-id>` (requires `--verified` flag if ambiguous with a local path)
- **GitHub Repository**: `scarlett-cli install https://github.com/user/repo[@ref]`
- **Local Directory**: `scarlett-cli install ./path/to/plugin`
- **Packaged Plugin**: `scarlett-cli install ./plugin.splugin`

#### Flags:
- `--verified`: Specifies that the source is a verified plugin name from the index.
- `--proxy`: Routes the download through `proxychains4` (Linux/macOS only).
- `--skip-playwright`: Skips the installation of Playwright dependencies.

### Platform Instructions

#### Linux / macOS

1. Navigate to your Scarlett root directory.
2. Activate the virtual environment:
   ```bash
   source Scarlett_env/bin/activate
   ```
3. Run the CLI command:
   ```bash
   ./scarlett-cli install <source>
   ```

#### Windows

1. Open PowerShell as Administrator.
2. Navigate to your Scarlett root directory.
3. Activate the virtual environment:
   ```powershell
   .\Scarlett_env\Scripts\Activate.ps1
   ```
4. Run the CLI command:
   ```powershell
   .\scarlett-cli.cmd install <source>
   ```

## Submit

1. Fork this repository.
2. Add your plugin source to `plugins/<id>/` with `plugin.json` and `__init__.py`.
3. Run `python3 scripts/build.py --check`.
4. Open a pull request. Do not edit `dist/` or `index.json`.

Plugins run with full access to the user's computer. Every pull request is reviewed by a maintainer before merging.
