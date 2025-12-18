# Modern Accounting Software - PySide6 Version

## Overview
This is a modern, professional rewrite of the accounting software using PySide6 (Qt for Python) instead of Tkinter. It features:

- **Modern UI/UX**: Clean, professional design with smooth animations
- **Better Performance**: Qt is more efficient than Tkinter
- **Professional Look**: Modern color palette, shadows, hover effects
- **All Features**: Complete migration of all functionality from Tkinter version

## Running the Application

```bash
python main_qt.py
```

## Features Implemented

### ✅ Completed
- Modern sidebar navigation with icons
- Dashboard with KPI cards
- Company management and login
- Modern styled tables and forms
- Professional color scheme

### 🚧 In Progress
- Ledger / Chart of Accounts page
- Manual Journal Entries
- Items & Purchases
- Sales & Invoices
- Reports (P&L, Balance Sheet, Trial Balance)
- Settings (Users, Export, Backup)

## Migration Status

The Qt version (`main_qt.py`) currently has:
- Dashboard page ✅
- Companies page ✅
- Login system ✅
- Modern UI framework ✅

All other pages are being migrated from `main_page.py` (Tkinter version).

## Next Steps

1. Complete migration of all pages to Qt
2. Add smooth page transition animations
3. Enhance form validation and error handling
4. Add keyboard shortcuts
5. Improve responsive design

## Dependencies

- PySide6 (Qt for Python)
- SQLite3 (included with Python)
- Standard library modules

