# HLL Geofences (Python Version)

This is a Python rewrite of the HLL Geofences tool.

## Installation

1.  **Install Python 3.10+**
2.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

## Configuration

1.  **Create a config file:**
    Copy `config.example.yml` to `config.yml` (if not already done).
    
    ```bash
    # You can use the provided config.yml in this directory
    ```

2.  **Edit `config.yml`:**
    Open `config.yml` in your text editor and fill in your server details:
    
    ```yaml
    Servers:
      - Host: 127.0.0.1        # Your Server IP
        Port: 7779             # RCON Port
        Password: your_password # RCON Password
        PunishAfterSeconds: 10
        # ... define fences ...
    ```

## Running

Run the application from the root of the `python_rewrite` directory (or the project root, adjusting paths):

```bash
# From e:\code\hll-geofences
python python_rewrite/src/main.py python_rewrite/config.yml
```

Or if you are inside `python_rewrite`:

```bash
cd python_rewrite
python src/main.py config.yml
```

## Testing

You can run the verification tests to ensure everything is set up correctly:

```bash
python test_worker.py
```
