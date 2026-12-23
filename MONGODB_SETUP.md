# MongoDB Setup and Management

## Current Status
✓ MongoDB v8.0.12 is installed  
✓ PyMongo library installed  
✓ MongoDB is currently running on `localhost:27017`

## Quick Start

### Start MongoDB
```powershell
# Using the startup script (recommended)
.\start-mongodb.ps1

# Or manually
mongod --dbpath "C:\data\db"
```

### Stop MongoDB
```powershell
# Using the stop script
.\stop-mongodb.ps1

# Or manually find and kill the process
Get-Process mongod | Stop-Process -Force
```

### Check MongoDB Status
```powershell
# Check if MongoDB is running
Get-Process mongod -ErrorAction SilentlyContinue

# Test connection from Django
python manage.py shell -c "from projects.rms.core.db import get_db; print('Connected:', get_db().name)"
```

## Configuration

### Connection Settings (`.env`)
```env
MONGODB_URI=mongodb://localhost:27017/foodu_saas
MONGODB_DB_NAME=foodu_saas
```

### Database Collections
The RMS project uses the following collections:
- `businesses` - Restaurant business accounts
- `outlets` - Restaurant outlet/branch locations
- `users` - User accounts
- `categories` - Menu categories
- `menuitems` - Menu items
- `orders` - Customer orders
- `diningtables` - Table management
- `floorareas` - Floor area layouts
- `customers` - Customer records
- `ingredients` - Inventory ingredients
- `stockmovements` - Stock tracking
- `counters` - Sequential ID generation

## Troubleshooting

### MongoDB Won't Start
1. Check if another instance is running: `Get-Process mongod`
2. Ensure data directory exists: `C:\data\db`
3. Check port 27017 is not in use: `netstat -ano | findstr :27017`

### Connection Errors
If you see `ServerSelectionTimeoutError`:
- MongoDB is not running → Run `.\start-mongodb.ps1`
- Firewall blocking connection → Check Windows Firewall settings
- Wrong connection string → Verify `MONGODB_URI` in `.env`

### Permission Issues
If MongoDB service won't start:
- Run PowerShell as Administrator
- Or use the `start-mongodb.ps1` script which uses a process instead

## MongoDB Shell (Optional)
```powershell
# Connect to MongoDB shell
mongosh

# Common commands
use foodu_saas          # Switch to database
show collections        # List all collections
db.users.find()         # Query users
db.businesses.find()    # Query businesses
```

## Automatic Startup (Optional)

To start MongoDB automatically on system boot:

1. Open PowerShell as Administrator
2. Run: `Start-Service MongoDB`
3. Set to automatic: `Set-Service -Name MongoDB -StartupType Automatic`

Or configure the MongoDB Windows service properly.

## Backup and Restore

### Backup
```powershell
mongodump --db foodu_saas --out C:\backups\mongodb
```

### Restore
```powershell
mongorestore --db foodu_saas C:\backups\mongodb\foodu_saas
```
