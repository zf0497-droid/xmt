# RQ Workers Setup

## Starting Redis

```bash
# macOS (using Homebrew)
brew install redis
brew services start redis

# Or run Redis manually
redis-server
```

## Starting RQ Workers

Start workers in separate terminal windows:

```bash
# Terminal 1: High priority worker (4 instances recommended)
cd backend
python worker.py high

# Terminal 2: Another high priority worker
python worker.py high

# Terminal 3: Normal priority worker
python worker.py normal
```

## Monitoring Workers

```bash
# Install RQ Dashboard (optional)
pip install rq-dashboard

# Start dashboard
rq-dashboard

# Access at http://localhost:9181
```

## Task Types

- **High Priority**: User-triggered requests (search, author fetch)
- **Normal Priority**: Background monitoring tasks

## Environment Variables

Add to `.env`:

```
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_URL=redis://localhost:6379/0
```
