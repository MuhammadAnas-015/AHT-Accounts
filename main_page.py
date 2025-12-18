import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import webbrowser
import csv
import shutil
from datetime import datetime

from db import get_connection, init_db


class BasePage(ttk.Frame):
    """Base class for all pages (screens)."""

    def __init__(self, parent, controller, title: str):
        super().__init__(parent)
        self.controller = controller

        # Page header
        header = ttk.Label(
            self,
            text=title,
            style="PageTitle.TLabel",
        )
        header.pack(anchor="w", padx=20, pady=(10, 5))

        # Content container
        self.content = ttk.Frame(self, padding=20)
        self.content.pack(fill="both", expand=True)


class DashboardPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Dashboard")

        self.controller = controller

        ttk.Label(
            self.content,
            text="Key metrics for your company at a glance.",
            style="Body.TLabel",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # Date filter for 'today' / custom range (for sales summary)
        ttk.Label(self.content, text="From (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=1, column=0, sticky="w", pady=2
        )
        self.entry_from_date = ttk.Entry(self.content, width=14)
        self.entry_from_date.grid(row=1, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="To (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=1, column=2, sticky="w", pady=2
        )
        self.entry_to_date = ttk.Entry(self.content, width=14)
        self.entry_to_date.grid(row=1, column=3, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="🔄 Refresh",
            style="Primary.TButton",
            command=self.refresh_metrics,
        ).grid(row=1, column=4, sticky="w", padx=(8, 0))

        # Metric cards
        self.lbl_total_sales = ttk.Label(self.content, text="Total Sales: 0.00", style="SectionTitle.TLabel")
        self.lbl_total_sales.grid(row=2, column=0, columnspan=2, sticky="w", pady=(12, 4))

        self.lbl_receivables = ttk.Label(self.content, text="Accounts Receivable: 0.00", style="SectionTitle.TLabel")
        self.lbl_receivables.grid(row=3, column=0, columnspan=2, sticky="w", pady=4)

        self.lbl_cash = ttk.Label(self.content, text="Cash: 0.00", style="SectionTitle.TLabel")
        self.lbl_cash.grid(row=2, column=2, columnspan=2, sticky="w", pady=(12, 4))

        self.lbl_bank = ttk.Label(self.content, text="Bank: 0.00", style="SectionTitle.TLabel")
        self.lbl_bank.grid(row=3, column=2, columnspan=2, sticky="w", pady=4)

        self.lbl_unpaid_invoices = ttk.Label(self.content, text="Unpaid invoices: 0", style="SectionTitle.TLabel")
        self.lbl_unpaid_invoices.grid(row=4, column=0, columnspan=2, sticky="w", pady=(12, 4))

        # Recent invoices table
        ttk.Label(self.content, text="Recent invoices", style="SectionTitle.TLabel").grid(
            row=5, column=0, columnspan=4, sticky="w", pady=(16, 4)
        )

        self.recent_invoices = ttk.Treeview(
            self.content,
            columns=("number", "date", "customer", "total", "status"),
            show="headings",
            height=8,
        )
        for col, title, width, anchor in [
            ("number", "Invoice #", 90, "w"),
            ("date", "Date", 90, "w"),
            ("customer", "Customer", 160, "w"),
            ("total", "Total", 80, "e"),
            ("status", "Status", 90, "w"),
        ]:
            self.recent_invoices.heading(col, text=title)
            self.recent_invoices.column(col, width=width, anchor=anchor)

        self.recent_invoices.grid(row=6, column=0, columnspan=5, sticky="nsew", pady=(0, 10))

        self.content.rowconfigure(6, weight=1)
        for col in range(5):
            self.content.columnconfigure(col, weight=1 if col in (1, 3) else 0)

        self.refresh_metrics()

    def refresh_metrics(self):
        """Recalculate dashboard KPIs for the logged-in company."""
        company_id = self.controller.current_company_id
        if not company_id:
            # Clear metrics if no company
            self.lbl_total_sales.config(text="Total Sales: 0.00")
            self.lbl_receivables.config(text="Accounts Receivable: 0.00")
            self.lbl_cash.config(text="Cash: 0.00")
            self.lbl_bank.config(text="Bank: 0.00")
            self.lbl_unpaid_invoices.config(text="Unpaid invoices: 0")
            self.recent_invoices.delete(*self.recent_invoices.get_children())
            return

        from_date = self.entry_from_date.get().strip() or None
        to_date = self.entry_to_date.get().strip() or None

        conn = get_connection()
        cur = conn.cursor()

        # Total sales (from invoices)
        params = [company_id]
        date_filter = ""
        if from_date:
            date_filter += " AND invoice_date >= ?"
            params.append(from_date)
        if to_date:
            date_filter += " AND invoice_date <= ?"
            params.append(to_date)

        cur.execute(
            f"""
            SELECT COALESCE(SUM(total_amount), 0) AS total_sales
            FROM invoices
            WHERE company_id = ?
            {date_filter}
            """,
            params,
        )
        total_sales = float(cur.fetchone()["total_sales"] or 0)

        # Helper to get account balance (debit - credit)
        def get_account_balance(name: str) -> float:
            cur.execute(
                """
                SELECT a.type,
                       COALESCE(SUM(jl.debit), 0) AS total_debit,
                       COALESCE(SUM(jl.credit), 0) AS total_credit
                FROM accounts a
                LEFT JOIN journal_lines jl ON jl.account_id = a.id
                LEFT JOIN journal_entries je ON je.id = jl.entry_id
                                               AND je.company_id = a.company_id
                WHERE a.company_id = ? AND a.name = ?
                """,
                (company_id, name),
            )
            row = cur.fetchone()
            if not row:
                return 0.0
            debit = float(row["total_debit"] or 0)
            credit = float(row["total_credit"] or 0)
            # Assets: normal debit; Liabilities/Equity: normal credit
            if row["type"] in ("Asset", "Expense"):
                return debit - credit
            else:
                return credit - debit

        ar_balance = get_account_balance("Accounts Receivable")
        cash_balance = get_account_balance("Cash")
        bank_balance = get_account_balance("Bank")

        # Unpaid invoice count
        cur.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM invoices
            WHERE company_id = ? AND status != 'Paid'
            """,
            (company_id,),
        )
        unpaid_count = int(cur.fetchone()["cnt"] or 0)

        # Recent invoices
        self.recent_invoices.delete(*self.recent_invoices.get_children())
        cur.execute(
            """
            SELECT inv.invoice_number, inv.invoice_date, inv.total_amount, inv.status,
                   c.name as customer_name
            FROM invoices inv
            JOIN customers c ON c.id = inv.customer_id
            WHERE inv.company_id = ?
            ORDER BY inv.invoice_date DESC, inv.id DESC
            LIMIT 10
            """,
            (company_id,),
        )
        for row in cur.fetchall():
            self.recent_invoices.insert(
                "",
                "end",
                values=(
                    row["invoice_number"],
                    row["invoice_date"],
                    row["customer_name"],
                    f"{row['total_amount']:.2f}",
                    row["status"],
                ),
            )

        conn.close()

        # Update labels
        self.lbl_total_sales.config(text=f"Total Sales: {total_sales:.2f}")
        self.lbl_receivables.config(text=f"Accounts Receivable: {ar_balance:.2f}")
        self.lbl_cash.config(text=f"Cash: {cash_balance:.2f}")
        self.lbl_bank.config(text=f"Bank: {bank_balance:.2f}")
        self.lbl_unpaid_invoices.config(text=f"Unpaid invoices: {unpaid_count}")


class CompanyPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Companies")

        ttk.Label(
            self.content,
            text="Manage your companies",
            style="Body.TLabel",
        ).grid(row=0, column=0, columnspan=2, sticky="w")

        # New company
        ttk.Label(self.content, text="Create a new company", style="SectionTitle.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(15, 5)
        )

        ttk.Label(self.content, text="Company name:", style="Body.TLabel").grid(
            row=2, column=0, sticky="w", pady=3
        )
        self.entry_company_name = ttk.Entry(self.content, width=40)
        self.entry_company_name.grid(row=2, column=1, sticky="w", pady=3)

        ttk.Label(self.content, text="Admin username:", style="Body.TLabel").grid(
            row=3, column=0, sticky="w", pady=3
        )
        self.entry_admin_user = ttk.Entry(self.content, width=30)
        self.entry_admin_user.grid(row=3, column=1, sticky="w", pady=3)

        ttk.Label(self.content, text="Admin password:", style="Body.TLabel").grid(
            row=4, column=0, sticky="w", pady=3
        )
        self.entry_admin_pass = ttk.Entry(self.content, width=30, show="*")
        self.entry_admin_pass.grid(row=4, column=1, sticky="w", pady=3)

        ttk.Button(
            self.content,
            text="➕ Create New Company",
            style="Primary.TButton",
            command=self.create_company,
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 0))

        # Existing company list
        ttk.Label(self.content, text="Open existing company", style="SectionTitle.TLabel").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(25, 5)
        )

        self.company_list = ttk.Treeview(
            self.content,
            columns=("name", "created_at"),
            show="headings",
            height=8,
        )
        self.company_list.heading("name", text="Company")
        self.company_list.heading("created_at", text="Created at")
        self.company_list.column("name", width=220)
        self.company_list.column("created_at", width=180)
        self.company_list.grid(row=7, column=0, columnspan=2, sticky="nsew", pady=(0, 10))

        self.content.rowconfigure(7, weight=1)
        self.content.columnconfigure(1, weight=1)

        self.company_list.bind("<Double-1>", self._on_open_company)

        self.refresh_companies()

    def create_company(self):
        name = self.entry_company_name.get().strip()
        username = self.entry_admin_user.get().strip()
        password = self.entry_admin_pass.get().strip()

        if not name or not username or not password:
            messagebox.showwarning("Missing information", "Please fill in company name, admin username, and password.")
            return

        import hashlib

        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("INSERT INTO companies (name) VALUES (?)", (name,))
            company_id = cur.lastrowid

            cur.execute(
                "INSERT INTO users (company_id, username, password_hash, is_admin) VALUES (?, ?, ?, 1)",
                (company_id, username, password_hash),
            )

            # Seed a basic chart of accounts for wholesale/retail
            default_accounts = [
                # Assets
                ("1000", "Cash", "Asset"),
                ("1100", "Bank", "Asset"),
                ("1200", "Accounts Receivable", "Asset"),
                ("1300", "Inventory", "Asset"),
                # Liabilities
                ("2000", "Accounts Payable", "Liability"),
                ("2100", "Sales Tax Payable", "Liability"),
                # Equity
                ("3000", "Owner's Capital", "Equity"),
                # Income
                ("4000", "Sales Revenue", "Income"),
                ("4100", "Sales Discounts", "Income"),
                # Expenses
                ("5000", "Cost of Goods Sold", "Expense"),
                ("5100", "Rent Expense", "Expense"),
                ("5200", "Salaries Expense", "Expense"),
            ]

            cur.executemany(
                "INSERT INTO accounts (company_id, code, name, type) VALUES (?, ?, ?, ?)",
                [(company_id, code, acc_name, acc_type) for (code, acc_name, acc_type) in default_accounts],
            )

            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover - simple GUI message
            messagebox.showerror("Error", f"Could not create company: {exc}")
            return

        messagebox.showinfo(
            "Company created",
            f"Company '{name}' created.\nAdmin user: {username}",
        )

        self.entry_company_name.delete(0, tk.END)
        self.entry_admin_user.delete(0, tk.END)
        self.entry_admin_pass.delete(0, tk.END)

        self.refresh_companies()

    def refresh_companies(self):
        """Load companies from the database into the list."""
        for row in self.company_list.get_children():
            self.company_list.delete(row)

        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, name, created_at FROM companies ORDER BY created_at DESC")
        for row in cur.fetchall():
            self.company_list.insert("", "end", iid=row["id"], values=(row["name"], row["created_at"]))
        conn.close()

    def _on_open_company(self, event):
        selection = self.company_list.selection()
        if not selection:
            return
        company_id = int(selection[0])
        self.controller.prompt_login_for_company(company_id)


class LedgerPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Ledger / Chart of Accounts")

        ttk.Label(
            self.content,
            text="Manage your chart of accounts. These accounts are specific to the company you are logged into.",
            style="Body.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # Filter by type
        ttk.Label(self.content, text="Filter by type:", style="Body.TLabel").grid(
            row=1, column=0, sticky="w", pady=3
        )
        self.filter_type = ttk.Combobox(
            self.content,
            values=["All", "Asset", "Liability", "Equity", "Income", "Expense"],
            state="readonly",
            width=18,
        )
        self.filter_type.current(0)
        self.filter_type.grid(row=1, column=1, sticky="w", pady=3)
        self.filter_type.bind("<<ComboboxSelected>>", lambda e: self.refresh_accounts())

        # Accounts table
        self.accounts_table = ttk.Treeview(
            self.content,
            columns=("code", "name", "type", "active"),
            show="headings",
            height=12,
        )
        self.accounts_table.heading("code", text="Code")
        self.accounts_table.heading("name", text="Account Name")
        self.accounts_table.heading("type", text="Type")
        self.accounts_table.heading("active", text="Active")

        self.accounts_table.column("code", width=90, anchor="w")
        self.accounts_table.column("name", width=260, anchor="w")
        self.accounts_table.column("type", width=110, anchor="w")
        self.accounts_table.column("active", width=70, anchor="center")

        self.accounts_table.grid(row=2, column=0, columnspan=4, sticky="nsew", pady=(5, 10))

        # New account section
        ttk.Label(self.content, text="Add new account", style="SectionTitle.TLabel").grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(10, 5)
        )

        ttk.Label(self.content, text="Code:", style="Body.TLabel").grid(row=4, column=0, sticky="w", pady=3)
        self.entry_code = ttk.Entry(self.content, width=12)
        self.entry_code.grid(row=4, column=1, sticky="w", pady=3)

        ttk.Label(self.content, text="Name:", style="Body.TLabel").grid(row=4, column=2, sticky="w", pady=3)
        self.entry_name = ttk.Entry(self.content, width=30)
        self.entry_name.grid(row=4, column=3, sticky="w", pady=3)

        ttk.Label(self.content, text="Type:", style="Body.TLabel").grid(row=5, column=0, sticky="w", pady=3)
        self.combo_type = ttk.Combobox(
            self.content,
            values=["Asset", "Liability", "Equity", "Income", "Expense"],
            state="readonly",
            width=18,
        )
        self.combo_type.grid(row=5, column=1, sticky="w", pady=3)

        ttk.Button(
            self.content,
            text="➕ Add Account",
            style="Primary.TButton",
            command=self.add_account,
        ).grid(row=5, column=3, sticky="e", pady=3)

        self.content.rowconfigure(2, weight=1)
        for col in range(4):
            self.content.columnconfigure(col, weight=1 if col in (1, 3) else 0)

        self.refresh_accounts()

    def refresh_accounts(self):
        """Load accounts for the current company into the table."""
        for row in self.accounts_table.get_children():
            self.accounts_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        selected_type = self.filter_type.get() if hasattr(self, "filter_type") else "All"

        conn = get_connection()
        cur = conn.cursor()
        if selected_type and selected_type != "All":
            cur.execute(
                """
                SELECT code, name, type, is_active
                FROM accounts
                WHERE company_id = ? AND type = ?
                ORDER BY code
                """,
                (company_id, selected_type),
            )
        else:
            cur.execute(
                """
                SELECT code, name, type, is_active
                FROM accounts
                WHERE company_id = ?
                ORDER BY type, code
                """,
                (company_id,),
            )

        for row in cur.fetchall():
            self.accounts_table.insert(
                "",
                "end",
                values=(row["code"], row["name"], row["type"], "Yes" if row["is_active"] else "No"),
            )

        conn.close()

    def add_account(self):
        """Create a new account for the current company."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        code = self.entry_code.get().strip()
        name = self.entry_name.get().strip()
        acc_type = self.combo_type.get().strip()

        if not code or not name or not acc_type:
            messagebox.showwarning("Missing information", "Please fill in code, name, and type.")
            return

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO accounts (company_id, code, name, type, is_active) VALUES (?, ?, ?, ?, 1)",
                (company_id, code, name, acc_type),
            )
            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover - simple GUI message
            messagebox.showerror("Error", f"Could not add account: {exc}")
            return

        self.entry_code.delete(0, tk.END)
        self.entry_name.delete(0, tk.END)
        self.combo_type.set("")

        self.refresh_accounts()


class InvoicesPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Sales & Invoices")

        ttk.Label(
            self.content,
            text="Create invoices, manage customers, and track receivables for the selected company.",
            style="Body.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # Customers section
        ttk.Label(self.content, text="Customers", style="SectionTitle.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(5, 5)
        )

        self.customers_table = ttk.Treeview(
            self.content,
            columns=("name", "phone", "email"),
            show="headings",
            height=6,
        )
        self.customers_table.heading("name", text="Name")
        self.customers_table.heading("phone", text="Phone")
        self.customers_table.heading("email", text="Email")

        self.customers_table.column("name", width=180, anchor="w")
        self.customers_table.column("phone", width=110, anchor="w")
        self.customers_table.column("email", width=180, anchor="w")

        self.customers_table.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(0, 10))

        # Add customer form
        ttk.Label(self.content, text="Add customer", style="SectionTitle.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(5, 5)
        )

        ttk.Label(self.content, text="Name:", style="Body.TLabel").grid(row=4, column=0, sticky="w", pady=2)
        self.entry_cust_name = ttk.Entry(self.content, width=28)
        self.entry_cust_name.grid(row=4, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Phone:", style="Body.TLabel").grid(row=5, column=0, sticky="w", pady=2)
        self.entry_cust_phone = ttk.Entry(self.content, width=28)
        self.entry_cust_phone.grid(row=5, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Email:", style="Body.TLabel").grid(row=6, column=0, sticky="w", pady=2)
        self.entry_cust_email = ttk.Entry(self.content, width=28)
        self.entry_cust_email.grid(row=6, column=1, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="➕ Add Customer",
            style="Primary.TButton",
            command=self.add_customer,
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 10))

        # Invoices section
        ttk.Label(self.content, text="Invoices", style="SectionTitle.TLabel").grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(5, 5)
        )

        self.invoices_table = ttk.Treeview(
            self.content,
            columns=("number", "date", "customer", "total", "status"),
            show="headings",
            height=8,
        )
        self.invoices_table.heading("number", text="Invoice #")
        self.invoices_table.heading("date", text="Date")
        self.invoices_table.heading("customer", text="Customer")
        self.invoices_table.heading("total", text="Total")
        self.invoices_table.heading("status", text="Status")

        self.invoices_table.column("number", width=100, anchor="w")
        self.invoices_table.column("date", width=90, anchor="w")
        self.invoices_table.column("customer", width=160, anchor="w")
        self.invoices_table.column("total", width=80, anchor="e")
        self.invoices_table.column("status", width=80, anchor="w")

        self.invoices_table.grid(row=2, column=2, columnspan=2, sticky="nsew", pady=(0, 10))

        # Invoice actions
        ttk.Button(
            self.content,
            text="🖨️ Preview / Print Invoice",
            style="Primary.TButton",
            command=self.preview_invoice,
        ).grid(row=3, column=2, columnspan=2, sticky="e", pady=(0, 4))

        # New invoice form
        ttk.Label(self.content, text="Create invoice", style="SectionTitle.TLabel").grid(
            row=4, column=2, columnspan=2, sticky="w", pady=(5, 5)
        )

        ttk.Label(self.content, text="Customer:", style="Body.TLabel").grid(row=5, column=2, sticky="w", pady=2)
        self.combo_invoice_customer = ttk.Combobox(self.content, state="readonly", width=24)
        self.combo_invoice_customer.grid(row=4, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Invoice #:", style="Body.TLabel").grid(row=6, column=2, sticky="w", pady=2)
        self.entry_invoice_number = ttk.Entry(self.content, width=26)
        self.entry_invoice_number.grid(row=5, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Date (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=7, column=2, sticky="w", pady=2
        )
        self.entry_invoice_date = ttk.Entry(self.content, width=26)
        self.entry_invoice_date.grid(row=6, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Total amount:", style="Body.TLabel").grid(
            row=8, column=2, sticky="w", pady=2
        )
        self.entry_invoice_total = ttk.Entry(self.content, width=26)
        self.entry_invoice_total.grid(row=7, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Tax rate (%):", style="Body.TLabel").grid(row=9, column=2, sticky="w", pady=2)
        self.entry_tax_rate = ttk.Entry(self.content, width=26)
        self.entry_tax_rate.grid(row=8, column=3, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="💾 Create Invoice",
            style="Primary.TButton",
            command=self.create_invoice,
        ).grid(row=10, column=2, columnspan=2, sticky="e", pady=(6, 0))

        # Payments section (record receipts against selected invoice)
        ttk.Label(self.content, text="Record payment for selected invoice", style="SectionTitle.TLabel").grid(
            row=11, column=2, columnspan=2, sticky="w", pady=(15, 5)
        )

        ttk.Label(self.content, text="Payment date (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=12, column=2, sticky="w", pady=2
        )
        self.entry_pay_date = ttk.Entry(self.content, width=26)
        self.entry_pay_date.grid(row=11, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Amount:", style="Body.TLabel").grid(row=13, column=2, sticky="w", pady=2)
        self.entry_pay_amount = ttk.Entry(self.content, width=26)
        self.entry_pay_amount.grid(row=12, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Method:", style="Body.TLabel").grid(row=14, column=2, sticky="w", pady=2)
        self.combo_pay_method = ttk.Combobox(
            self.content,
            values=["Cash", "Bank"],
            state="readonly",
            width=24,
        )
        self.combo_pay_method.grid(row=13, column=3, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="✅ Record Payment",
            style="Primary.TButton",
            command=self.record_payment,
        ).grid(row=15, column=2, columnspan=2, sticky="e", pady=(6, 0))

        # Layout stretch
        self.content.rowconfigure(2, weight=1)
        self.content.columnconfigure(1, weight=1)
        self.content.columnconfigure(3, weight=1)

        self.refresh_customers()
        self.refresh_invoices()

    def preview_invoice(self):
        """Open a simple print-friendly preview window for the selected invoice."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        selection = self.invoices_table.selection()
        if not selection:
            messagebox.showinfo("No invoice selected", "Please select an invoice in the table first.")
            return

        invoice_id = int(selection[0])

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT inv.invoice_number, inv.invoice_date, inv.total_amount, inv.status,
                   c.name as customer_name, c.email as customer_email, c.phone as customer_phone
            FROM invoices inv
            JOIN customers c ON c.id = inv.customer_id
            WHERE inv.id = ? AND inv.company_id = ?
            """,
            (invoice_id, company_id),
        )
        inv = cur.fetchone()
        conn.close()

        if not inv:
            messagebox.showerror("Error", "Could not load the selected invoice.")
            return

        company_name = self.controller.current_user["company_name"] if self.controller.current_user else "Company"

        win = tk.Toplevel(self)
        win.title(f"Invoice {inv['invoice_number']} - Preview")
        win.geometry("600x600")

        header = tk.Label(
            win,
            text=f"{company_name}\nINVOICE",
            font=("Segoe UI", 14, "bold"),
            justify="center",
        )
        header.pack(pady=(10, 10))

        body = tk.Text(win, wrap="word", font=("Segoe UI", 10))
        body.pack(fill="both", expand=True, padx=12, pady=4)

        lines = []
        lines.append(f"Invoice #: {inv['invoice_number']}")
        lines.append(f"Date: {inv['invoice_date']}")
        lines.append("")
        lines.append("Bill To:")
        lines.append(f"  {inv['customer_name']}")
        if inv["customer_phone"]:
            lines.append(f"  Phone: {inv['customer_phone']}")
        if inv["customer_email"]:
            lines.append(f"  Email: {inv['customer_email']}")
        lines.append("")
        lines.append("Summary:")
        lines.append(f"  Total amount: {inv['total_amount']:.2f}")
        lines.append(f"  Status: {inv['status']}")
        lines.append("")
        lines.append("Thank you for your business.")

        body.insert("1.0", "\n".join(lines))
        body.config(state="disabled")

        def export_html():
            filename = f"invoice_{inv['invoice_number']}.html"
            html = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Invoice {inv['invoice_number']}</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 40px; }}
    h1 {{ font-size: 22px; margin-bottom: 4px; }}
    h2 {{ font-size: 18px; margin-top: 30px; }}
    .section {{ margin-top: 20px; }}
  </style>
</head>
<body>
  <h1>{company_name}</h1>
  <h2>Invoice</h2>
  <p><strong>Invoice #:</strong> {inv['invoice_number']}<br>
     <strong>Date:</strong> {inv['invoice_date']}</p>

  <div class="section">
    <h3>Bill To</h3>
    <p>{inv['customer_name']}<br>
       {inv['customer_phone'] or ''}<br>
       {inv['customer_email'] or ''}</p>
  </div>

  <div class="section">
    <h3>Summary</h3>
    <p><strong>Total amount:</strong> {inv['total_amount']:.2f}<br>
       <strong>Status:</strong> {inv['status']}</p>
  </div>

  <p class="section">Thank you for your business.</p>
</body>
</html>
"""
            try:
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(html)
                webbrowser.open(filename)
                messagebox.showinfo(
                    "Exported",
                    f"Invoice exported to {filename}.\nUse your browser's Print menu to print or save as PDF.",
                )
            except Exception as exc:  # pragma: no cover - GUI message
                messagebox.showerror("Error", f"Could not export invoice: {exc}")

        export_btn = ttk.Button(win, text="Export to HTML for printing", command=export_html)
        export_btn.pack(pady=6)

    def record_payment(self):
        """Record a payment for the selected invoice and post it to the ledger."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        selection = self.invoices_table.selection()
        if not selection:
            messagebox.showinfo("No invoice selected", "Please select an invoice in the table first.")
            return

        invoice_id = int(selection[0])

        pay_date = self.entry_pay_date.get().strip()
        pay_amount_text = self.entry_pay_amount.get().strip()
        method = self.combo_pay_method.get().strip() or "Bank"

        if not pay_date or not pay_amount_text:
            messagebox.showwarning("Missing information", "Please fill in payment date and amount.")
            return

        try:
            pay_amount = float(pay_amount_text)
        except ValueError:
            messagebox.showwarning("Invalid number", "Payment amount must be a number.")
            return

        if pay_amount <= 0:
            messagebox.showwarning("Invalid amount", "Payment amount must be greater than zero.")
            return

        conn = get_connection()
        cur = conn.cursor()

        # Get invoice details
        cur.execute(
            "SELECT invoice_number, invoice_date, total_amount, status FROM invoices WHERE id = ? AND company_id = ?",
            (invoice_id, company_id),
        )
        invoice = cur.fetchone()
        if not invoice:
            conn.close()
            messagebox.showerror("Error", "Could not find the selected invoice.")
            return

        # Total paid so far
        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) AS paid FROM payments WHERE invoice_id = ? AND company_id = ?",
            (invoice_id, company_id),
        )
        already_paid = float(cur.fetchone()["paid"])

        if already_paid + pay_amount - invoice["total_amount"] > 0.01:
            conn.close()
            messagebox.showwarning("Too much", "Payment would exceed the invoice total.")
            return

        # Insert payment record
        cur.execute(
            """
            INSERT INTO payments (company_id, invoice_id, payment_date, amount, method)
            VALUES (?, ?, ?, ?, ?)
            """,
            (company_id, invoice_id, pay_date, pay_amount, method),
        )

        # Determine new invoice status
        new_paid_total = already_paid + pay_amount
        total = float(invoice["total_amount"])
        if abs(new_paid_total - total) <= 0.01:
            new_status = "Paid"
        elif new_paid_total > 0:
            new_status = "Partially Paid"
        else:
            new_status = "Unpaid"

        cur.execute(
            "UPDATE invoices SET status = ? WHERE id = ?",
            (new_status, invoice_id),
        )

        # Post payment to ledger: DR Cash/Bank, CR Accounts Receivable
        def get_account_id(account_name: str) -> int | None:
            cur.execute(
                "SELECT id FROM accounts WHERE company_id = ? AND name = ? LIMIT 1",
                (company_id, account_name),
            )
            row = cur.fetchone()
            return int(row["id"]) if row else None

        if method == "Cash":
            cash_or_bank_name = "Cash"
        else:
            cash_or_bank_name = "Bank"

        cash_or_bank_id = get_account_id(cash_or_bank_name)
        ar_id = get_account_id("Accounts Receivable")

        if not (cash_or_bank_id and ar_id):
            messagebox.showwarning(
                "Ledger warning",
                "Payment saved but could not post to ledger because required accounts are missing.\n"
                "Make sure 'Cash', 'Bank', and 'Accounts Receivable' exist in your chart of accounts.",
            )
        else:
            memo = f"Payment for Invoice {invoice['invoice_number']}"
            cur.execute(
                """
                INSERT INTO journal_entries (company_id, entry_date, memo)
                VALUES (?, ?, ?)
                """,
                (company_id, pay_date, memo),
            )
            entry_id = cur.lastrowid

            # Debit Cash/Bank
            cur.execute(
                """
                INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                VALUES (?, ?, ?, 0)
                """,
                (entry_id, cash_or_bank_id, pay_amount),
            )

            # Credit Accounts Receivable
            cur.execute(
                """
                INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                VALUES (?, ?, 0, ?)
                """,
                (entry_id, ar_id, pay_amount),
            )

        conn.commit()
        conn.close()

        # Clear inputs and refresh
        self.entry_pay_date.delete(0, tk.END)
        self.entry_pay_amount.delete(0, tk.END)
        self.combo_pay_method.set("")

        self.refresh_invoices()

    def refresh_customers(self):
        """Load customers for the current company."""
        for row in self.customers_table.get_children():
            self.customers_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name, phone, email FROM customers WHERE company_id = ? ORDER BY name",
            (company_id,),
        )
        customers = cur.fetchall()
        conn.close()

        display_names = []
        for row in customers:
            self.customers_table.insert(
                "",
                "end",
                iid=row["id"],
                values=(row["name"], row["phone"] or "", row["email"] or ""),
            )
            display_names.append(f"{row['id']} - {row['name']}")

        # Update customer combobox for invoice form
        self.combo_invoice_customer["values"] = display_names

    def refresh_invoices(self):
        """Load invoices for the current company."""
        for row in self.invoices_table.get_children():
            self.invoices_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT inv.id, inv.invoice_number, inv.invoice_date, inv.total_amount, inv.status,
                   c.name as customer_name
            FROM invoices inv
            JOIN customers c ON c.id = inv.customer_id
            WHERE inv.company_id = ?
            ORDER BY inv.invoice_date DESC, inv.invoice_number
            """,
            (company_id,),
        )
        for row in cur.fetchall():
            self.invoices_table.insert(
                "",
                "end",
                iid=row["id"],
                values=(
                    row["invoice_number"],
                    row["invoice_date"],
                    row["customer_name"],
                    f"{row['total_amount']:.2f}",
                    row["status"],
                ),
            )
        conn.close()

    def add_customer(self):
        """Insert a new customer for the current company."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        name = self.entry_cust_name.get().strip()
        phone = self.entry_cust_phone.get().strip()
        email = self.entry_cust_email.get().strip()

        if not name:
            messagebox.showwarning("Missing information", "Customer name is required.")
            return

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO customers (company_id, name, email, phone) VALUES (?, ?, ?, ?)",
                (company_id, name, email, phone),
            )
            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover - simple GUI message
            messagebox.showerror("Error", f"Could not add customer: {exc}")
            return

        self.entry_cust_name.delete(0, tk.END)
        self.entry_cust_phone.delete(0, tk.END)
        self.entry_cust_email.delete(0, tk.END)

        self.refresh_customers()

    def create_invoice(self):
        """Create an invoice and store it in the database (simple header-level invoice)."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        customer_display = self.combo_invoice_customer.get().strip()
        invoice_number = self.entry_invoice_number.get().strip()
        invoice_date = self.entry_invoice_date.get().strip()
        total_text = self.entry_invoice_total.get().strip()
        tax_text = self.entry_tax_rate.get().strip() or "0"

        if not customer_display or not invoice_number or not invoice_date or not total_text:
            messagebox.showwarning("Missing information", "Please fill in all invoice fields.")
            return

        try:
            customer_id = int(customer_display.split("-", 1)[0].strip())
        except ValueError:
            messagebox.showwarning("Invalid customer", "Please select a valid customer from the list.")
            return

        try:
            total_amount = float(total_text)
            tax_rate = float(tax_text)
        except ValueError:
            messagebox.showwarning("Invalid number", "Total amount and tax rate must be numbers.")
            return

        # Calculate net + tax from a tax-inclusive total (typical retail scenario)
        if tax_rate > 0:
            net_amount = total_amount / (1 + tax_rate / 100.0)
            tax_amount = total_amount - net_amount
        else:
            net_amount = total_amount
            tax_amount = 0.0

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO invoices (company_id, customer_id, invoice_number, invoice_date, total_amount, status)
                VALUES (?, ?, ?, ?, ?, 'Unpaid')
                """,
                (company_id, customer_id, invoice_number, invoice_date, total_amount),
            )
            invoice_id = cur.lastrowid

            # Post to ledger: DR Accounts Receivable, CR Sales Revenue, CR Sales Tax Payable
            # Look up required accounts for this company
            def get_account_id(account_name: str) -> int | None:
                cur.execute(
                    "SELECT id FROM accounts WHERE company_id = ? AND name = ? LIMIT 1",
                    (company_id, account_name),
                )
                row = cur.fetchone()
                return int(row["id"]) if row else None

            ar_id = get_account_id("Accounts Receivable")
            sales_id = get_account_id("Sales Revenue")
            tax_id = get_account_id("Sales Tax Payable") if tax_amount > 0 else None

            if not (ar_id and sales_id):
                # If core accounts missing, still save invoice but warn the user
                messagebox.showwarning(
                    "Ledger warning",
                    "Invoice saved but could not post to ledger because core accounts are missing.\n"
                    "Make sure 'Accounts Receivable' and 'Sales Revenue' exist in your chart of accounts.",
                )
            else:
                # Create journal entry header
                memo = f"Invoice {invoice_number}"
                cur.execute(
                    """
                    INSERT INTO journal_entries (company_id, entry_date, memo)
                    VALUES (?, ?, ?)
                    """,
                    (company_id, invoice_date, memo),
                )
                entry_id = cur.lastrowid

                # Debit Accounts Receivable (total)
                cur.execute(
                    """
                    INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                    VALUES (?, ?, ?, 0)
                    """,
                    (entry_id, ar_id, total_amount),
                )

                # Credit Sales Revenue (net)
                cur.execute(
                    """
                    INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                    VALUES (?, ?, 0, ?)
                    """,
                    (entry_id, sales_id, net_amount),
                )

                # Credit Sales Tax Payable (tax portion) if applicable and account exists
                if tax_amount > 0 and tax_id:
                    cur.execute(
                        """
                        INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                        VALUES (?, ?, 0, ?)
                        """,
                        (entry_id, tax_id, tax_amount),
                    )

            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover - simple GUI message
            messagebox.showerror("Error", f"Could not create invoice: {exc}")
            return

        self.entry_invoice_number.delete(0, tk.END)
        self.entry_invoice_date.delete(0, tk.END)
        self.entry_invoice_total.delete(0, tk.END)
        self.entry_tax_rate.delete(0, tk.END)

        self.refresh_invoices()


class ReportsPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Reports")

        ttk.Label(
            self.content,
            text="Generate basic financial reports for the current company.",
            style="Body.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # Date range inputs
        ttk.Label(self.content, text="From date (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=1, column=0, sticky="w", pady=2
        )
        self.entry_from_date = ttk.Entry(self.content, width=16)
        self.entry_from_date.grid(row=1, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="To date (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=1, column=2, sticky="w", pady=2
        )
        self.entry_to_date = ttk.Entry(self.content, width=16)
        self.entry_to_date.grid(row=1, column=3, sticky="w", pady=2)

        # Buttons
        ttk.Button(
            self.content,
            text="📄 Profit & Loss",
            style="Primary.TButton",
            command=self.show_profit_and_loss,
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 6))

        ttk.Button(
            self.content,
            text="🧾 Trial Balance",
            style="Primary.TButton",
            command=self.show_trial_balance,
        ).grid(row=2, column=2, sticky="w", pady=(6, 6))

        ttk.Button(
            self.content,
            text="📊 Balance Sheet",
            style="Primary.TButton",
            command=self.show_balance_sheet,
        ).grid(row=2, column=3, sticky="w", pady=(6, 6))

        # Results table
        self.report_title = ttk.Label(self.content, text="", style="SectionTitle.TLabel")
        self.report_title.grid(row=3, column=0, columnspan=4, sticky="w", pady=(10, 5))

        self.report_table = ttk.Treeview(
            self.content,
            columns=("col1", "col2", "col3"),
            show="headings",
            height=18,
        )
        self.report_table.grid(row=4, column=0, columnspan=4, sticky="nsew", pady=(0, 10))

        self.content.rowconfigure(4, weight=1)
        for col in range(4):
            self.content.columnconfigure(col, weight=1)

    def _clear_table(self, headers):
        """Reset report table columns and headings."""
        self.report_table.delete(*self.report_table.get_children())
        self.report_table["columns"] = tuple(f"c{i}" for i in range(1, len(headers) + 1))
        for i, header in enumerate(headers, start=1):
            col_id = f"c{i}"
            self.report_table.heading(col_id, text=header)
            anchor = "e" if "Amount" in header or "Balance" in header else "w"
            width = 140 if "Amount" in header or "Balance" in header else 220
            self.report_table.column(col_id, anchor=anchor, width=width)

    def _get_date_filters(self):
        from_date = self.entry_from_date.get().strip() or None
        to_date = self.entry_to_date.get().strip() or None
        return from_date, to_date

    def show_profit_and_loss(self):
        """Simple P&L: Income minus Expense for selected period."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        from_date, to_date = self._get_date_filters()

        conn = get_connection()
        cur = conn.cursor()

        # Income accounts
        params = [company_id]
        date_filter = ""
        if from_date:
            date_filter += " AND je.entry_date >= ?"
            params.append(from_date)
        if to_date:
            date_filter += " AND je.entry_date <= ?"
            params.append(to_date)

        cur.execute(
            f"""
            SELECT a.name AS account_name,
                   SUM(jl.credit - jl.debit) AS amount
            FROM journal_lines jl
            JOIN journal_entries je ON je.id = jl.entry_id
            JOIN accounts a ON a.id = jl.account_id
            WHERE je.company_id = ?
              AND a.type = 'Income'
              {date_filter}
            GROUP BY a.name
            HAVING ABS(SUM(jl.credit - jl.debit)) > 0.005
            ORDER BY a.name
            """,
            params,
        )
        income_rows = cur.fetchall()

        # Expense accounts
        params_exp = [company_id]
        date_filter_exp = ""
        if from_date:
            date_filter_exp += " AND je.entry_date >= ?"
            params_exp.append(from_date)
        if to_date:
            date_filter_exp += " AND je.entry_date <= ?"
            params_exp.append(to_date)

        cur.execute(
            f"""
            SELECT a.name AS account_name,
                   SUM(jl.debit - jl.credit) AS amount
            FROM journal_lines jl
            JOIN journal_entries je ON je.id = jl.entry_id
            JOIN accounts a ON a.id = jl.account_id
            WHERE je.company_id = ?
              AND a.type = 'Expense'
              {date_filter_exp}
            GROUP BY a.name
            HAVING ABS(SUM(jl.debit - jl.credit)) > 0.005
            ORDER BY a.name
            """,
            params_exp,
        )
        expense_rows = cur.fetchall()

        conn.close()

        self.report_title.config(text="Profit & Loss")
        self._clear_table(["Account", "Type", "Amount"])

        total_income = 0.0
        total_expense = 0.0

        for row in income_rows:
            amount = float(row["amount"])
            total_income += amount
            self.report_table.insert("", "end", values=(row["account_name"], "Income", f"{amount:.2f}"))

        # Separator
        if income_rows or expense_rows:
            self.report_table.insert("", "end", values=("", "", ""))

        for row in expense_rows:
            amount = float(row["amount"])
            total_expense += amount
            self.report_table.insert("", "end", values=(row["account_name"], "Expense", f"{amount:.2f}"))

        # Totals and net profit
        if income_rows or expense_rows:
            self.report_table.insert("", "end", values=("", "", ""))

        self.report_table.insert("", "end", values=("Total Income", "", f"{total_income:.2f}"))
        self.report_table.insert("", "end", values=("Total Expenses", "", f"{total_expense:.2f}"))
        net = total_income - total_expense
        self.report_table.insert("", "end", values=("Net Profit" if net >= 0 else "Net Loss", "", f"{net:.2f}"))

    def show_trial_balance(self):
        """Trial balance: list of accounts with debit/credit balances."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        from_date, to_date = self._get_date_filters()

        conn = get_connection()
        cur = conn.cursor()

        params = [company_id]
        date_filter = ""
        if from_date:
            date_filter += " AND je.entry_date >= ?"
            params.append(from_date)
        if to_date:
            date_filter += " AND je.entry_date <= ?"
            params.append(to_date)

        cur.execute(
            f"""
            SELECT a.code, a.name,
                   SUM(jl.debit) AS total_debit,
                   SUM(jl.credit) AS total_credit
            FROM accounts a
            LEFT JOIN journal_lines jl ON jl.account_id = a.id
            LEFT JOIN journal_entries je ON je.id = jl.entry_id
                                          AND je.company_id = a.company_id
                                          {date_filter}
            WHERE a.company_id = ?
            GROUP BY a.code, a.name
            ORDER BY a.code
            """,
            params,
        )
        rows = cur.fetchall()
        conn.close()

        self.report_title.config(text="Trial Balance")
        self._clear_table(["Code", "Account", "Balance"])

        total_balance = 0.0
        for row in rows:
            debit = float(row["total_debit"] or 0)
            credit = float(row["total_credit"] or 0)
            balance = debit - credit
            if abs(balance) < 0.005:
                continue
            total_balance += balance
            self.report_table.insert(
                "",
                "end",
                values=(row["code"], row["name"], f"{balance:.2f}"),
            )

        # Total line
        self.report_table.insert("", "end", values=("", "", ""))
        self.report_table.insert("", "end", values=("", "Total balance (Debit - Credit)", f"{total_balance:.2f}"))

    def show_balance_sheet(self):
        """Balance Sheet: Assets, Liabilities, Equity based on account balances."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        from_date, to_date = self._get_date_filters()

        conn = get_connection()
        cur = conn.cursor()

        params = [company_id]
        date_filter = ""
        if from_date:
            date_filter += " AND je.entry_date >= ?"
            params.append(from_date)
        if to_date:
            date_filter += " AND je.entry_date <= ?"
            params.append(to_date)

        # Helper to fetch balances by account type
        def fetch_by_type(acc_type: str):
            q_params = [company_id]
            q_date_filter = ""
            if from_date:
                q_date_filter += " AND je.entry_date >= ?"
                q_params.append(from_date)
            if to_date:
                q_date_filter += " AND je.entry_date <= ?"
                q_params.append(to_date)

            cur.execute(
                f"""
                SELECT a.code, a.name,
                       SUM(jl.debit) AS total_debit,
                       SUM(jl.credit) AS total_credit
                FROM accounts a
                LEFT JOIN journal_lines jl ON jl.account_id = a.id
                LEFT JOIN journal_entries je ON je.id = jl.entry_id
                                              AND je.company_id = a.company_id
                                              {q_date_filter}
                WHERE a.company_id = ? AND a.type = ?
                GROUP BY a.code, a.name
                ORDER BY a.code
                """,
                q_params + [acc_type],
            )
            return cur.fetchall()

        assets = fetch_by_type("Asset")
        liabilities = fetch_by_type("Liability")
        equity = fetch_by_type("Equity")

        conn.close()

        self.report_title.config(text="Balance Sheet")
        self._clear_table(["Section", "Account", "Balance"])

        total_assets = 0.0
        total_liab = 0.0
        total_equity = 0.0

        # Assets (normal debit balance)
        if assets:
            self.report_table.insert("", "end", values=("Assets", "", ""))
        for row in assets:
            debit = float(row["total_debit"] or 0)
            credit = float(row["total_credit"] or 0)
            balance = debit - credit
            if abs(balance) < 0.005:
                continue
            total_assets += balance
            self.report_table.insert(
                "",
                "end",
                values=("Assets", f"{row['code']} {row['name']}", f"{balance:.2f}"),
            )

        if assets:
            self.report_table.insert("", "end", values=("", "", ""))

        # Liabilities (normal credit balance)
        if liabilities:
            self.report_table.insert("", "end", values=("Liabilities", "", ""))
        for row in liabilities:
            debit = float(row["total_debit"] or 0)
            credit = float(row["total_credit"] or 0)
            balance = credit - debit  # invert sign to show normal credit as positive
            if abs(balance) < 0.005:
                continue
            total_liab += balance
            self.report_table.insert(
                "",
                "end",
                values=("Liabilities", f"{row['code']} {row['name']}", f"{balance:.2f}"),
            )

        if liabilities:
            self.report_table.insert("", "end", values=("", "", ""))

        # Equity (normal credit balance)
        if equity:
            self.report_table.insert("", "end", values=("Equity", "", ""))
        for row in equity:
            debit = float(row["total_debit"] or 0)
            credit = float(row["total_credit"] or 0)
            balance = credit - debit
            if abs(balance) < 0.005:
                continue
            total_equity += balance
            self.report_table.insert(
                "",
                "end",
                values=("Equity", f"{row['code']} {row['name']}", f"{balance:.2f}"),
            )

        # Totals
        self.report_table.insert("", "end", values=("", "", ""))
        self.report_table.insert("", "end", values=("Total Assets", "", f"{total_assets:.2f}"))
        self.report_table.insert(
            "",
            "end",
            values=("Total Liabilities + Equity", "", f"{(total_liab + total_equity):.2f}"),
        )


class SettingsPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Settings")

        self.controller = controller

        ttk.Label(
            self.content,
            text="Manage users and basic settings for this company.",
            style="Body.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # Users section
        ttk.Label(self.content, text="Users", style="SectionTitle.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(5, 5)
        )

        self.users_table = ttk.Treeview(
            self.content,
            columns=("username", "role", "created_at"),
            show="headings",
            height=8,
        )
        self.users_table.heading("username", text="Username")
        self.users_table.heading("role", text="Role")
        self.users_table.heading("created_at", text="Created at")
        self.users_table.column("username", width=160, anchor="w")
        self.users_table.column("role", width=80, anchor="w")
        self.users_table.column("created_at", width=180, anchor="w")
        self.users_table.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(0, 10))

        # Add user form
        ttk.Label(self.content, text="Add user", style="SectionTitle.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(5, 5)
        )

        ttk.Label(self.content, text="Username:", style="Body.TLabel").grid(row=4, column=0, sticky="w", pady=2)
        self.entry_new_username = ttk.Entry(self.content, width=20)
        self.entry_new_username.grid(row=4, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Password:", style="Body.TLabel").grid(row=5, column=0, sticky="w", pady=2)
        self.entry_new_password = ttk.Entry(self.content, width=20, show="*")
        self.entry_new_password.grid(row=5, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Role:", style="Body.TLabel").grid(row=6, column=0, sticky="w", pady=2)
        self.combo_new_role = ttk.Combobox(
            self.content,
            values=["Admin", "Staff"],
            state="readonly",
            width=18,
        )
        self.combo_new_role.grid(row=6, column=1, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="➕ Add User",
            style="Primary.TButton",
            command=self.add_user,
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 10))

        # Change password for selected user
        ttk.Label(self.content, text="Change password (selected user)", style="SectionTitle.TLabel").grid(
            row=3, column=2, columnspan=2, sticky="w", pady=(5, 5)
        )

        ttk.Label(self.content, text="New password:", style="Body.TLabel").grid(
            row=4, column=2, sticky="w", pady=2
        )
        self.entry_change_password = ttk.Entry(self.content, width=20, show="*")
        self.entry_change_password.grid(row=4, column=3, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="🔒 Change Password",
            style="Primary.TButton",
            command=self.change_password,
        ).grid(row=5, column=2, columnspan=2, sticky="w", pady=(4, 10))

        # Export / backup section
        ttk.Label(self.content, text="Data export & backup", style="SectionTitle.TLabel").grid(
            row=8, column=0, columnspan=4, sticky="w", pady=(15, 5)
        )

        ttk.Button(
            self.content,
            text="⬇ Export customers to CSV",
            style="Primary.TButton",
            command=self.export_customers,
        ).grid(row=9, column=0, columnspan=2, sticky="w", pady=(2, 2))

        ttk.Button(
            self.content,
            text="⬇ Export invoices to CSV",
            style="Primary.TButton",
            command=self.export_invoices,
        ).grid(row=10, column=0, columnspan=2, sticky="w", pady=(2, 2))

        ttk.Button(
            self.content,
            text="⬇ Export ledger (journal) to CSV",
            style="Primary.TButton",
            command=self.export_ledger,
        ).grid(row=11, column=0, columnspan=2, sticky="w", pady=(2, 2))

        ttk.Button(
            self.content,
            text="💾 Backup database",
            style="Primary.TButton",
            command=self.backup_database,
        ).grid(row=9, column=2, columnspan=2, sticky="w", pady=(2, 2))

        self.content.rowconfigure(2, weight=1)
        self.content.columnconfigure(1, weight=1)
        self.content.columnconfigure(3, weight=1)

        self.refresh_users()

    def refresh_users(self):
        for row in self.users_table.get_children():
            self.users_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, username, is_admin, created_at
            FROM users
            WHERE company_id = ?
            ORDER BY username
            """,
            (company_id,),
        )
        for row in cur.fetchall():
            role = "Admin" if row["is_admin"] else "Staff"
            self.users_table.insert(
                "",
                "end",
                iid=row["id"],
                values=(row["username"], role, row["created_at"]),
            )
        conn.close()

    def add_user(self):
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        # Only admins can add users
        if not (self.controller.current_user and self.controller.current_user.get("is_admin")):
            messagebox.showwarning("Permission denied", "Only admin users can add new users.")
            return

        username = self.entry_new_username.get().strip()
        password = self.entry_new_password.get().strip()
        role = self.combo_new_role.get().strip() or "Staff"

        if not username or not password:
            messagebox.showwarning("Missing information", "Please fill in username and password.")
            return

        import hashlib

        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        is_admin = 1 if role == "Admin" else 0

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO users (company_id, username, password_hash, is_admin)
                VALUES (?, ?, ?, ?)
                """,
                (company_id, username, password_hash, is_admin),
            )
            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover - GUI message
            messagebox.showerror("Error", f"Could not add user: {exc}")
            return

        self.entry_new_username.delete(0, tk.END)
        self.entry_new_password.delete(0, tk.END)
        self.combo_new_role.set("")

        self.refresh_users()

    def change_password(self):
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        selection = self.users_table.selection()
        if not selection:
            messagebox.showinfo("No user selected", "Please select a user in the table first.")
            return

        user_id = int(selection[0])
        new_password = self.entry_change_password.get().strip()
        if not new_password:
            messagebox.showwarning("Missing information", "Please enter a new password.")
            return

        # Only admins or the user themselves can change the password
        if not self.controller.current_user:
            messagebox.showwarning("Permission denied", "You must be logged in.")
            return

        is_admin = self.controller.current_user.get("is_admin", False)
        current_user_id = self.controller.current_user.get("id")
        if not (is_admin or current_user_id == user_id):
            messagebox.showwarning("Permission denied", "You can only change your own password unless you are admin.")
            return

        import hashlib

        password_hash = hashlib.sha256(new_password.encode("utf-8")).hexdigest()

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND company_id = ?",
                (password_hash, user_id, company_id),
            )
            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Error", f"Could not change password: {exc}")
            return

        self.entry_change_password.delete(0, tk.END)
        messagebox.showinfo("Password changed", "Password updated successfully.")

    def _get_company_id_checked(self) -> int | None:
        if not self.controller.current_company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return None
        return self.controller.current_company_id

    def export_customers(self):
        company_id = self._get_company_id_checked()
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT name, email, phone FROM customers WHERE company_id = ? ORDER BY name",
            (company_id,),
        )
        rows = cur.fetchall()
        conn.close()

        filename = "customers_export.csv"
        try:
            with open(filename, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Name", "Email", "Phone"])
                for r in rows:
                    writer.writerow([r["name"], r["email"] or "", r["phone"] or ""])
            messagebox.showinfo("Exported", f"Customers exported to {filename}")
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Error", f"Could not export customers: {exc}")

    def export_invoices(self):
        company_id = self._get_company_id_checked()
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT inv.invoice_number, inv.invoice_date, inv.total_amount, inv.status,
                   c.name as customer_name
            FROM invoices inv
            JOIN customers c ON c.id = inv.customer_id
            WHERE inv.company_id = ?
            ORDER BY inv.invoice_date, inv.invoice_number
            """,
            (company_id,),
        )
        rows = cur.fetchall()
        conn.close()

        filename = "invoices_export.csv"
        try:
            with open(filename, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Invoice #", "Date", "Customer", "Total", "Status"])
                for r in rows:
                    writer.writerow(
                        [
                            r["invoice_number"],
                            r["invoice_date"],
                            r["customer_name"],
                            f"{r['total_amount']:.2f}",
                            r["status"],
                        ]
                    )
            messagebox.showinfo("Exported", f"Invoices exported to {filename}")
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Error", f"Could not export invoices: {exc}")

    def export_ledger(self):
        company_id = self._get_company_id_checked()
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT je.entry_date, je.memo,
                   a.code as account_code, a.name as account_name,
                   jl.debit, jl.credit
            FROM journal_lines jl
            JOIN journal_entries je ON je.id = jl.entry_id
            JOIN accounts a ON a.id = jl.account_id
            WHERE je.company_id = ?
            ORDER BY je.entry_date, je.id, jl.id
            """,
            (company_id,),
        )
        rows = cur.fetchall()
        conn.close()

        filename = "ledger_export.csv"
        try:
            with open(filename, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Date", "Memo", "Account Code", "Account Name", "Debit", "Credit"])
                for r in rows:
                    writer.writerow(
                        [
                            r["entry_date"],
                            r["memo"] or "",
                            r["account_code"],
                            r["account_name"],
                            f"{(r['debit'] or 0):.2f}",
                            f"{(r['credit'] or 0):.2f}",
                        ]
                    )
            messagebox.showinfo("Exported", f"Ledger exported to {filename}")
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Error", f"Could not export ledger: {exc}")

    def backup_database(self):
        # Simple file copy of accounting.db with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        src = "accounting.db"
        dest = f"accounting_backup_{timestamp}.db"
        try:
            shutil.copy2(src, dest)
            messagebox.showinfo("Backup created", f"Database backed up to {dest}")
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Error", f"Could not backup database: {exc}")


class ManualJournalPage(BasePage):
    """Page for creating manual journal entries (adjustments, opening balances, etc.)."""

    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Manual Journal Entries")

        ttk.Label(
            self.content,
            text="Create manual journal entries for adjustments, opening balances, or corrections.",
            style="Body.TLabel",
            wraplength=700,
            justify="left",
        ).grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 10))

        # Entry header fields
        ttk.Label(self.content, text="Entry Date (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=1, column=0, sticky="w", pady=3
        )
        self.entry_date = ttk.Entry(self.content, width=18)
        self.entry_date.grid(row=1, column=1, sticky="w", pady=3)

        ttk.Label(self.content, text="Memo/Description:", style="Body.TLabel").grid(
            row=1, column=2, sticky="w", pady=3, padx=(10, 0)
        )
        self.entry_memo = ttk.Entry(self.content, width=35)
        self.entry_memo.grid(row=1, column=3, columnspan=2, sticky="w", pady=3)

        # Journal lines table
        ttk.Label(self.content, text="Journal Lines (Debits and Credits)", style="SectionTitle.TLabel").grid(
            row=2, column=0, columnspan=5, sticky="w", pady=(15, 5)
        )

        self.lines_table = ttk.Treeview(
            self.content,
            columns=("account", "debit", "credit"),
            show="headings",
            height=10,
        )
        self.lines_table.heading("account", text="Account")
        self.lines_table.heading("debit", text="Debit")
        self.lines_table.heading("credit", text="Credit")
        self.lines_table.column("account", width=280, anchor="w")
        self.lines_table.column("debit", width=120, anchor="e")
        self.lines_table.column("credit", width=120, anchor="e")
        self.lines_table.grid(row=3, column=0, columnspan=5, sticky="nsew", pady=(0, 10))

        # Add line form
        ttk.Label(self.content, text="Add line", style="SectionTitle.TLabel").grid(
            row=4, column=0, columnspan=5, sticky="w", pady=(5, 5)
        )

        ttk.Label(self.content, text="Account:", style="Body.TLabel").grid(row=5, column=0, sticky="w", pady=2)
        self.combo_account = ttk.Combobox(self.content, state="readonly", width=32)
        self.combo_account.grid(row=5, column=1, columnspan=2, sticky="w", pady=2)

        ttk.Label(self.content, text="Debit:", style="Body.TLabel").grid(row=5, column=3, sticky="w", pady=2, padx=(10, 0))
        self.entry_debit = ttk.Entry(self.content, width=14)
        self.entry_debit.grid(row=5, column=4, sticky="w", pady=2)

        ttk.Label(self.content, text="Credit:", style="Body.TLabel").grid(row=6, column=0, sticky="w", pady=2)
        self.entry_credit = ttk.Entry(self.content, width=14)
        self.entry_credit.grid(row=6, column=1, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="➕ Add Line",
            style="Primary.TButton",
            command=self.add_line,
        ).grid(row=6, column=2, sticky="w", padx=(10, 0), pady=2)

        ttk.Button(
            self.content,
            text="🗑️ Remove Selected Line",
            command=self.remove_line,
        ).grid(row=6, column=3, sticky="w", padx=(10, 0), pady=2)

        # Balance check and save
        self.lbl_balance = ttk.Label(self.content, text="Total Debits: 0.00 | Total Credits: 0.00 | Balance: 0.00", style="Body.TLabel")
        self.lbl_balance.grid(row=7, column=0, columnspan=5, sticky="w", pady=(10, 5))

        ttk.Button(
            self.content,
            text="💾 Post Journal Entry",
            style="Primary.TButton",
            command=self.post_entry,
        ).grid(row=8, column=0, columnspan=2, sticky="w", pady=(5, 0))

        ttk.Button(
            self.content,
            text="🔄 Clear Form",
            command=self.clear_form,
        ).grid(row=8, column=2, sticky="w", padx=(10, 0), pady=(5, 0))

        # Recent entries table
        ttk.Label(self.content, text="Recent Journal Entries", style="SectionTitle.TLabel").grid(
            row=9, column=0, columnspan=5, sticky="w", pady=(20, 5)
        )

        self.recent_table = ttk.Treeview(
            self.content,
            columns=("date", "memo", "lines"),
            show="headings",
            height=8,
        )
        self.recent_table.heading("date", text="Date")
        self.recent_table.heading("memo", text="Memo")
        self.recent_table.heading("lines", text="Lines")
        self.recent_table.column("date", width=110, anchor="w")
        self.recent_table.column("memo", width=350, anchor="w")
        self.recent_table.column("lines", width=80, anchor="center")
        self.recent_table.grid(row=10, column=0, columnspan=5, sticky="nsew", pady=(0, 10))

        self.content.rowconfigure(3, weight=1)
        self.content.rowconfigure(10, weight=1)
        for col in range(5):
            self.content.columnconfigure(col, weight=1 if col in (1, 3) else 0)

        self.journal_lines = []  # List of (account_id, account_name, debit, credit)
        self.refresh_accounts()
        self.refresh_recent_entries()
        self.update_balance_label()

    def refresh_accounts(self):
        """Load accounts for the current company into the dropdown."""
        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT id, code, name FROM accounts WHERE company_id = ? AND is_active = 1 ORDER BY code",
            (company_id,),
        )
        accounts = cur.fetchall()
        conn.close()

        display_list = []
        self.account_map = {}  # display_string -> account_id
        for row in accounts:
            display = f"{row['code']} - {row['name']}"
            display_list.append(display)
            self.account_map[display] = row["id"]

        self.combo_account["values"] = display_list

    def add_line(self):
        """Add a line to the journal entry."""
        account_display = self.combo_account.get().strip()
        debit_text = self.entry_debit.get().strip() or "0"
        credit_text = self.entry_credit.get().strip() or "0"

        if not account_display:
            messagebox.showwarning("Missing account", "Please select an account.")
            return

        try:
            debit = float(debit_text) if debit_text else 0.0
            credit = float(credit_text) if credit_text else 0.0
        except ValueError:
            messagebox.showwarning("Invalid number", "Debit and credit must be numbers.")
            return

        if debit < 0 or credit < 0:
            messagebox.showwarning("Invalid amount", "Debit and credit cannot be negative.")
            return

        if debit > 0 and credit > 0:
            messagebox.showwarning("Invalid entry", "A line cannot have both debit and credit amounts.")
            return

        if debit == 0 and credit == 0:
            messagebox.showwarning("Invalid entry", "Either debit or credit must be greater than zero.")
            return

        account_id = self.account_map.get(account_display)
        if not account_id:
            messagebox.showerror("Error", "Selected account not found.")
            return

        # Add to internal list
        self.journal_lines.append((account_id, account_display, debit, credit))

        # Update table
        self.lines_table.insert("", "end", values=(account_display, f"{debit:.2f}", f"{credit:.2f}"))

        # Clear inputs
        self.entry_debit.delete(0, tk.END)
        self.entry_credit.delete(0, tk.END)

        self.update_balance_label()

    def remove_line(self):
        """Remove the selected line from the journal entry."""
        selection = self.lines_table.selection()
        if not selection:
            messagebox.showinfo("No selection", "Please select a line to remove.")
            return

        index = self.lines_table.index(selection[0])
        self.lines_table.delete(selection[0])
        self.journal_lines.pop(index)
        self.update_balance_label()

    def update_balance_label(self):
        """Update the balance label showing totals and whether entry is balanced."""
        total_debit = sum(line[2] for line in self.journal_lines)
        total_credit = sum(line[3] for line in self.journal_lines)
        balance = total_debit - total_credit

        status_color = "green" if abs(balance) < 0.01 else "red"
        self.lbl_balance.config(
            text=f"Total Debits: {total_debit:.2f} | Total Credits: {total_credit:.2f} | Balance: {balance:.2f}",
            foreground=status_color if abs(balance) >= 0.01 else "#111827",
        )

    def clear_form(self):
        """Clear all inputs and lines."""
        self.entry_date.delete(0, tk.END)
        self.entry_memo.delete(0, tk.END)
        self.entry_debit.delete(0, tk.END)
        self.entry_credit.delete(0, tk.END)
        self.combo_account.set("")
        for row in self.lines_table.get_children():
            self.lines_table.delete(row)
        self.journal_lines = []
        self.update_balance_label()

    def post_entry(self):
        """Post the journal entry to the database."""
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        entry_date = self.entry_date.get().strip()
        memo = self.entry_memo.get().strip() or "Manual Journal Entry"

        if not entry_date:
            messagebox.showwarning("Missing date", "Please enter an entry date.")
            return

        if len(self.journal_lines) < 2:
            messagebox.showwarning("Insufficient lines", "A journal entry must have at least 2 lines.")
            return

        total_debit = sum(line[2] for line in self.journal_lines)
        total_credit = sum(line[3] for line in self.journal_lines)
        balance = abs(total_debit - total_credit)

        if balance >= 0.01:
            messagebox.showwarning(
                "Unbalanced entry",
                f"Journal entry is not balanced. Difference: {balance:.2f}\n"
                "Total debits must equal total credits.",
            )
            return

        try:
            conn = get_connection()
            cur = conn.cursor()

            # Create journal entry header
            cur.execute(
                "INSERT INTO journal_entries (company_id, entry_date, memo) VALUES (?, ?, ?)",
                (company_id, entry_date, memo),
            )
            entry_id = cur.lastrowid

            # Insert journal lines
            for account_id, account_name, debit, credit in self.journal_lines:
                cur.execute(
                    "INSERT INTO journal_lines (entry_id, account_id, debit, credit) VALUES (?, ?, ?, ?)",
                    (entry_id, account_id, debit, credit),
                )

            conn.commit()
            conn.close()

            messagebox.showinfo("Success", f"Journal entry posted successfully.\nEntry ID: {entry_id}")
            self.clear_form()
            self.refresh_recent_entries()

        except Exception as exc:
            messagebox.showerror("Error", f"Could not post journal entry: {exc}")

    def refresh_recent_entries(self):
        """Load recent journal entries for display."""
        for row in self.recent_table.get_children():
            self.recent_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT je.id, je.entry_date, je.memo,
                   COUNT(jl.id) as line_count
            FROM journal_entries je
            LEFT JOIN journal_lines jl ON jl.entry_id = je.id
            WHERE je.company_id = ?
            GROUP BY je.id, je.entry_date, je.memo
            ORDER BY je.entry_date DESC, je.id DESC
            LIMIT 20
            """,
            (company_id,),
        )
        for row in cur.fetchall():
            self.recent_table.insert(
                "",
                "end",
                values=(row["entry_date"], row["memo"] or "", row["line_count"]),
            )
        conn.close()


class InventoryPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent, controller, "Items & Purchases")

        ttk.Label(
            self.content,
            text="Manage your items and purchase bills. Purchases will update Inventory and Cash/Bank in the ledger.",
            style="Body.TLabel",
            wraplength=760,
            justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # Items section
        ttk.Label(self.content, text="Items / Products", style="SectionTitle.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(5, 5)
        )

        self.items_table = ttk.Treeview(
            self.content,
            columns=("code", "name", "unit", "purchase_price", "sale_price", "qty", "value"),
            show="headings",
            height=7,
        )
        for col, title, width, anchor in [
            ("code", "Code", 70, "w"),
            ("name", "Name", 150, "w"),
            ("unit", "Unit", 60, "w"),
            ("purchase_price", "Purchase Price", 90, "e"),
            ("sale_price", "Sale Price", 90, "e"),
            ("qty", "Qty purchased", 100, "e"),
            ("value", "Value at cost", 110, "e"),
        ]:
            self.items_table.heading(col, text=title)
            self.items_table.column(col, width=width, anchor=anchor)

        self.items_table.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(0, 8))

        # Add item form
        ttk.Label(self.content, text="Add item", style="SectionTitle.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(4, 4)
        )

        ttk.Label(self.content, text="Code:", style="Body.TLabel").grid(row=4, column=0, sticky="w", pady=2)
        self.entry_item_code = ttk.Entry(self.content, width=12)
        self.entry_item_code.grid(row=4, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Name:", style="Body.TLabel").grid(row=5, column=0, sticky="w", pady=2)
        self.entry_item_name = ttk.Entry(self.content, width=24)
        self.entry_item_name.grid(row=5, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Unit:", style="Body.TLabel").grid(row=6, column=0, sticky="w", pady=2)
        self.entry_item_unit = ttk.Entry(self.content, width=12)
        self.entry_item_unit.grid(row=6, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Purchase price:", style="Body.TLabel").grid(
            row=7, column=0, sticky="w", pady=2
        )
        self.entry_item_purchase_price = ttk.Entry(self.content, width=12)
        self.entry_item_purchase_price.grid(row=7, column=1, sticky="w", pady=2)

        ttk.Label(self.content, text="Sale price:", style="Body.TLabel").grid(row=8, column=0, sticky="w", pady=2)
        self.entry_item_sale_price = ttk.Entry(self.content, width=12)
        self.entry_item_sale_price.grid(row=8, column=1, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="➕ Add Item",
            style="Primary.TButton",
            command=self.add_item,
        ).grid(row=9, column=0, columnspan=2, sticky="w", pady=(4, 10))

        # Purchases section
        ttk.Label(self.content, text="Purchase bills", style="SectionTitle.TLabel").grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(5, 5)
        )

        self.purchases_table = ttk.Treeview(
            self.content,
            columns=("bill", "date", "supplier", "total", "method"),
            show="headings",
            height=7,
        )
        for col, title, width, anchor in [
            ("bill", "Bill #", 80, "w"),
            ("date", "Date", 90, "w"),
            ("supplier", "Supplier", 150, "w"),
            ("total", "Total", 90, "e"),
            ("method", "Method", 80, "w"),
        ]:
            self.purchases_table.heading(col, text=title)
            self.purchases_table.column(col, width=width, anchor=anchor)

        self.purchases_table.grid(row=2, column=2, columnspan=2, sticky="nsew", pady=(0, 8))

        # New purchase form
        ttk.Label(self.content, text="New purchase", style="SectionTitle.TLabel").grid(
            row=3, column=2, columnspan=2, sticky="w", pady=(4, 4)
        )

        ttk.Label(self.content, text="Supplier:", style="Body.TLabel").grid(row=4, column=2, sticky="w", pady=2)
        self.entry_supplier = ttk.Entry(self.content, width=24)
        self.entry_supplier.grid(row=4, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Bill #:", style="Body.TLabel").grid(row=5, column=2, sticky="w", pady=2)
        self.entry_bill_number = ttk.Entry(self.content, width=24)
        self.entry_bill_number.grid(row=5, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Bill date (YYYY-MM-DD):", style="Body.TLabel").grid(
            row=6, column=2, sticky="w", pady=2
        )
        self.entry_bill_date = ttk.Entry(self.content, width=24)
        self.entry_bill_date.grid(row=6, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Item:", style="Body.TLabel").grid(row=7, column=2, sticky="w", pady=2)
        self.combo_purchase_item = ttk.Combobox(self.content, state="readonly", width=22)
        self.combo_purchase_item.grid(row=7, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Quantity:", style="Body.TLabel").grid(row=8, column=2, sticky="w", pady=2)
        self.entry_qty = ttk.Entry(self.content, width=24)
        self.entry_qty.grid(row=8, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Unit price:", style="Body.TLabel").grid(row=9, column=2, sticky="w", pady=2)
        self.entry_unit_price = ttk.Entry(self.content, width=24)
        self.entry_unit_price.grid(row=9, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Tax rate (%):", style="Body.TLabel").grid(row=10, column=2, sticky="w", pady=2)
        self.entry_purchase_tax = ttk.Entry(self.content, width=24)
        self.entry_purchase_tax.grid(row=10, column=3, sticky="w", pady=2)

        ttk.Label(self.content, text="Payment method:", style="Body.TLabel").grid(
            row=11, column=2, sticky="w", pady=2
        )
        self.combo_payment_method = ttk.Combobox(
            self.content,
            values=["Cash", "Bank"],
            state="readonly",
            width=22,
        )
        self.combo_payment_method.grid(row=11, column=3, sticky="w", pady=2)

        ttk.Button(
            self.content,
            text="💾 Save Purchase",
            style="Primary.TButton",
            command=self.save_purchase,
        ).grid(row=12, column=2, columnspan=2, sticky="e", pady=(6, 0))

        self.content.rowconfigure(2, weight=1)
        self.content.columnconfigure(1, weight=1)
        self.content.columnconfigure(3, weight=1)

        self.refresh_items()
        self.refresh_purchases()

    def refresh_items(self):
        for row in self.items_table.get_children():
            self.items_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT i.id,
                   i.code,
                   i.name,
                   i.unit,
                   i.purchase_price,
                   i.sale_price,
                   COALESCE(SUM(pl.quantity), 0) AS qty_purchased,
                   COALESCE(SUM(pl.quantity * pl.unit_price), 0) AS value_purchased
            FROM items i
            LEFT JOIN purchase_lines pl ON pl.item_id = i.id
            LEFT JOIN purchases p ON p.id = pl.purchase_id AND p.company_id = i.company_id
            WHERE i.company_id = ?
            GROUP BY i.id, i.code, i.name, i.unit, i.purchase_price, i.sale_price
            ORDER BY i.code
            """,
            (company_id,),
        )
        items = cur.fetchall()
        conn.close()

        display_items = []
        for row in items:
            self.items_table.insert(
                "",
                "end",
                iid=row["id"],
                values=(
                    row["code"],
                    row["name"],
                    row["unit"] or "",
                    f"{(row['purchase_price'] or 0):.2f}",
                    f"{(row['sale_price'] or 0):.2f}",
                    f"{(row['qty_purchased'] or 0):.2f}",
                    f"{(row['value_purchased'] or 0):.2f}",
                ),
            )
            display_items.append(f"{row['id']} - {row['name']}")

        self.combo_purchase_item["values"] = display_items

    def refresh_purchases(self):
        for row in self.purchases_table.get_children():
            self.purchases_table.delete(row)

        company_id = self.controller.current_company_id
        if not company_id:
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, bill_number, bill_date, supplier_name, total_amount, payment_method
            FROM purchases
            WHERE company_id = ?
            ORDER BY bill_date DESC, id DESC
            """,
            (company_id,),
        )
        for row in cur.fetchall():
            self.purchases_table.insert(
                "",
                "end",
                iid=row["id"],
                values=(
                    row["bill_number"],
                    row["bill_date"],
                    row["supplier_name"],
                    f"{row['total_amount']:.2f}",
                    row["payment_method"],
                ),
            )
        conn.close()

    def add_item(self):
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        code = self.entry_item_code.get().strip()
        name = self.entry_item_name.get().strip()
        unit = self.entry_item_unit.get().strip()
        purchase_price_text = self.entry_item_purchase_price.get().strip() or "0"
        sale_price_text = self.entry_item_sale_price.get().strip() or "0"

        if not code or not name:
            messagebox.showwarning("Missing information", "Please fill in code and name for the item.")
            return

        try:
            purchase_price = float(purchase_price_text)
            sale_price = float(sale_price_text)
        except ValueError:
            messagebox.showwarning("Invalid number", "Purchase and sale price must be numbers.")
            return

        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO items (company_id, code, name, unit, purchase_price, sale_price)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (company_id, code, name, unit, purchase_price, sale_price),
            )
            conn.commit()
            conn.close()
        except Exception as exc:  # pragma: no cover - simple GUI message
            messagebox.showerror("Error", f"Could not add item: {exc}")
            return

        self.entry_item_code.delete(0, tk.END)
        self.entry_item_name.delete(0, tk.END)
        self.entry_item_unit.delete(0, tk.END)
        self.entry_item_purchase_price.delete(0, tk.END)
        self.entry_item_sale_price.delete(0, tk.END)

        self.refresh_items()

    def save_purchase(self):
        company_id = self.controller.current_company_id
        if not company_id:
            messagebox.showinfo("No company", "Please log in to a company first.")
            return

        supplier = self.entry_supplier.get().strip()
        bill_number = self.entry_bill_number.get().strip()
        bill_date = self.entry_bill_date.get().strip()
        item_display = self.combo_purchase_item.get().strip()
        qty_text = self.entry_qty.get().strip()
        price_text = self.entry_unit_price.get().strip()
        tax_text = self.entry_purchase_tax.get().strip() or "0"
        method = self.combo_payment_method.get().strip() or "Bank"

        if not supplier or not bill_number or not bill_date or not item_display or not qty_text or not price_text:
            messagebox.showwarning("Missing information", "Please fill in all purchase fields.")
            return

        try:
            item_id = int(item_display.split("-", 1)[0].strip())
        except ValueError:
            messagebox.showwarning("Invalid item", "Please select a valid item from the list.")
            return

        try:
            qty = float(qty_text)
            unit_price = float(price_text)
            tax_rate = float(tax_text)
        except ValueError:
            messagebox.showwarning("Invalid number", "Quantity, price and tax rate must be numbers.")
            return

        if qty <= 0 or unit_price <= 0:
            messagebox.showwarning("Invalid values", "Quantity and unit price must be greater than zero.")
            return

        line_total = qty * unit_price
        if tax_rate > 0:
            tax_amount = line_total * tax_rate / 100.0
        else:
            tax_amount = 0.0
        total_amount = line_total + tax_amount

        conn = get_connection()
        cur = conn.cursor()

        try:
            # Save purchase header
            cur.execute(
                """
                INSERT INTO purchases (company_id, supplier_name, bill_number, bill_date, total_amount, payment_method)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (company_id, supplier, bill_number, bill_date, total_amount, method),
            )
            purchase_id = cur.lastrowid

            # Save purchase line
            cur.execute(
                """
                INSERT INTO purchase_lines (purchase_id, item_id, quantity, unit_price, tax_rate)
                VALUES (?, ?, ?, ?, ?)
                """,
                (purchase_id, item_id, qty, unit_price, tax_rate),
            )

            # Post to ledger: DR Inventory, CR Cash/Bank
            def get_account_id(account_name: str) -> int | None:
                cur.execute(
                    "SELECT id FROM accounts WHERE company_id = ? AND name = ? LIMIT 1",
                    (company_id, account_name),
                )
                row = cur.fetchone()
                return int(row["id"]) if row else None

            inventory_id = get_account_id("Inventory")
            cash_or_bank_name = "Cash" if method == "Cash" else "Bank"
            cash_or_bank_id = get_account_id(cash_or_bank_name)

            if not (inventory_id and cash_or_bank_id):
                messagebox.showwarning(
                    "Ledger warning",
                    "Purchase saved but could not post to ledger because required accounts are missing.\n"
                    "Make sure 'Inventory', 'Cash', and 'Bank' exist in your chart of accounts.",
                )
            else:
                memo = f"Purchase {bill_number}"
                cur.execute(
                    """
                    INSERT INTO journal_entries (company_id, entry_date, memo)
                    VALUES (?, ?, ?)
                    """,
                    (company_id, bill_date, memo),
                )
                entry_id = cur.lastrowid

                # Debit Inventory (total including tax)
                cur.execute(
                    """
                    INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                    VALUES (?, ?, ?, 0)
                    """,
                    (entry_id, inventory_id, total_amount),
                )

                # Credit Cash/Bank
                cur.execute(
                    """
                    INSERT INTO journal_lines (entry_id, account_id, debit, credit)
                    VALUES (?, ?, 0, ?)
                    """,
                    (entry_id, cash_or_bank_id, total_amount),
                )

            conn.commit()
        except Exception as exc:  # pragma: no cover - simple GUI message
            conn.rollback()
            conn.close()
            messagebox.showerror("Error", f"Could not save purchase: {exc}")
            return

        conn.close()

        # Clear form
        self.entry_supplier.delete(0, tk.END)
        self.entry_bill_number.delete(0, tk.END)
        self.entry_bill_date.delete(0, tk.END)
        self.combo_purchase_item.set("")
        self.entry_qty.delete(0, tk.END)
        self.entry_unit_price.delete(0, tk.END)
        self.entry_purchase_tax.delete(0, tk.END)
        self.combo_payment_method.set("")

        self.refresh_purchases()

class AccountingApp(tk.Tk):
    """Main application window with sidebar navigation and content area."""

    def __init__(self):
        super().__init__()

        self.title("💼 Accounting Software")
        self.geometry("1200x720")
        self.minsize(1000, 600)

        # Session state (must be set before creating pages that may read it)
        self.current_company_id = None
        self.current_user = None

        self._configure_styles()

        # Overall background
        self.configure(bg="#e5e7eb")

        # Top title bar
        title_bar = tk.Frame(self, bg="#2563eb", height=56)
        title_bar.pack(side="top", fill="x")

        title_label = tk.Label(
            title_bar,
            text="💼  Accounting Software",
            font=("Segoe UI", 18, "bold"),
            bg="#2563eb",
            fg="white",
            pady=8,
        )
        title_label.pack(side="left", padx=20)

        # Main layout: sidebar + content
        main_frame = tk.Frame(self, bg="#e5e7eb")
        main_frame.pack(fill="both", expand=True)

        # Sidebar
        sidebar = tk.Frame(main_frame, bg="#0f172a", width=260)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        # App logo / tagline
        logo_frame = tk.Frame(sidebar, bg="#0f172a")
        logo_frame.pack(fill="x", pady=(20, 10))

        logo_label = tk.Label(
            logo_frame,
            text="Your Business,\nOrganized.",
            font=("Segoe UI", 12, "bold"),
            bg="#0f172a",
            fg="#e5e7eb",
            justify="left",
        )
        logo_label.pack(anchor="w", padx=20)

        tagline_label = tk.Label(
            logo_frame,
            text="Stay on top of cash, invoices,\n and tax—effortlessly.",
            font=("Segoe UI", 9),
            bg="#0f172a",
            fg="#9ca3af",
            justify="left",
        )
        tagline_label.pack(anchor="w", padx=20, pady=(4, 0))

        # Sidebar navigation buttons
        nav_frame = tk.Frame(sidebar, bg="#0f172a")
        nav_frame.pack(fill="x", pady=(20, 0))

        self.nav_buttons = {}

        def add_nav_button(text, page_key, icon=""):
            full_text = f"{icon}  {text}" if icon else text
            btn = tk.Button(
                nav_frame,
                text=full_text,
                font=("Segoe UI", 10, "bold"),
                bg="#0f172a",
                fg="#e5e7eb",
                activebackground="#1e293b",
                activeforeground="#ffffff",
                relief="flat",
                anchor="w",
                padx=20,
                pady=8,
                borderwidth=0,
                command=lambda key=page_key: self.show_page(key),
            )
            btn.pack(fill="x")
            self.nav_buttons[page_key] = btn

        add_nav_button("Dashboard", "Dashboard", icon="🏠")
        add_nav_button("Companies", "Companies", icon="🏢")
        add_nav_button("Ledger", "Ledger", icon="📒")
        add_nav_button("Manual Journal", "ManualJournal", icon="📝")
        add_nav_button("Items & Purchases", "Inventory", icon="📦")
        add_nav_button("Sales & Invoices", "Invoices", icon="🧾")
        add_nav_button("Reports", "Reports", icon="📊")
        add_nav_button("Settings", "Settings", icon="⚙️")

        # Exit button pinned to bottom
        exit_frame = tk.Frame(sidebar, bg="#0f172a")
        exit_frame.pack(side="bottom", fill="x", pady=10)

        exit_button = tk.Button(
            exit_frame,
            text="❌  Exit",
            font=("Segoe UI", 10, "bold"),
            bg="#b91c1c",
            fg="white",
            activebackground="#dc2626",
            activeforeground="white",
            relief="flat",
            padx=20,
            pady=8,
            borderwidth=0,
            command=self.quit,
        )
        exit_button.pack(fill="x", padx=16, pady=(0, 8))

        # Content area (where pages are stacked)
        content_bg = tk.Frame(main_frame, bg="#e5e7eb")
        content_bg.pack(side="left", fill="both", expand=True)

        self.page_container = ttk.Frame(content_bg, padding=10)
        self.page_container.pack(fill="both", expand=True)

        # Initialize pages
        self.pages = {}
        for PageClass, key in [
            (DashboardPage, "Dashboard"),
            (CompanyPage, "Companies"),
            (LedgerPage, "Ledger"),
            (ManualJournalPage, "ManualJournal"),
            (InventoryPage, "Inventory"),
            (InvoicesPage, "Invoices"),
            (ReportsPage, "Reports"),
            (SettingsPage, "Settings"),
        ]:
            page = PageClass(self.page_container, self)
            self.pages[key] = page
            page.grid(row=0, column=0, sticky="nsew")

        self.page_container.rowconfigure(0, weight=1)
        self.page_container.columnconfigure(0, weight=1)

        # Footer
        footer = tk.Label(
            self,
            text="© 2025 Accounting Software – Custom solution for your business",
            bg="#e5e7eb",
            fg="#6b7280",
            font=("Segoe UI", 9),
        )
        footer.pack(side="bottom", pady=6)

        # Start on companies to choose or create a company
        self.show_page("Companies")

    def _configure_styles(self):
        style = ttk.Style(self)
        # Use a modern theme where available
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "PageTitle.TLabel",
            font=("Segoe UI", 16, "bold"),
            foreground="#111827",
        )
        style.configure(
            "SectionTitle.TLabel",
            font=("Segoe UI", 11, "bold"),
            foreground="#111827",
        )
        style.configure(
            "Body.TLabel",
            font=("Segoe UI", 10),
            foreground="#111827",
        )
        style.configure(
            "Muted.TLabel",
            font=("Segoe UI", 9),
            foreground="#6b7280",
        )

        style.configure(
            "Primary.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 6),
        )

    def show_page(self, key: str):
        """Raise the requested page and update sidebar highlighting."""
        # Block access to business pages until a user is logged in
        protected_pages = {"Dashboard", "Ledger", "ManualJournal", "Inventory", "Invoices", "Reports", "Settings"}
        if key in protected_pages and not self.current_user:
            messagebox.showinfo("Login required", "Please select a company and log in first.")
            key = "Companies"

        # Role-based access control (simple: Admin vs Staff)
        if self.current_user:
            is_admin = bool(self.current_user.get("is_admin"))
            staff_restricted = {"Ledger", "ManualJournal", "Inventory", "Reports", "Settings"}
            if not is_admin and key in staff_restricted:
                messagebox.showwarning(
                    "Permission denied",
                    "Your role does not allow access to this section. Please contact an admin user.",
                )
                key = "Dashboard"

        page = self.pages.get(key)
        if not page:
            return

        # Let pages react when they are shown (e.g., refresh data)
        if key == "Dashboard" and hasattr(page, "refresh_metrics"):
            page.refresh_metrics()
        if key == "Ledger" and hasattr(page, "refresh_accounts"):
            page.refresh_accounts()
        if key == "ManualJournal" and hasattr(page, "refresh_accounts"):
            page.refresh_accounts()
            if hasattr(page, "refresh_recent_entries"):
                page.refresh_recent_entries()
        if key == "Inventory":
            if hasattr(page, "refresh_items"):
                page.refresh_items()
            if hasattr(page, "refresh_purchases"):
                page.refresh_purchases()
        if key == "Invoices":
            if hasattr(page, "refresh_customers"):
                page.refresh_customers()
            if hasattr(page, "refresh_invoices"):
                page.refresh_invoices()

        page.tkraise()

        # Simple visual feedback on active nav item
        for name, btn in self.nav_buttons.items():
            if name == key:
                btn.configure(bg="#1d4ed8")
            else:
                btn.configure(bg="#0f172a")

    def prompt_login_for_company(self, company_id: int):
        """Prompt user for username/password and validate against the DB."""
        # Ask for username and password with simple dialogs
        username = simpledialog.askstring("Login", "Username:", parent=self)
        if username is None:
            return
        password = simpledialog.askstring("Login", "Password:", parent=self, show="*")
        if password is None:
            return

        import hashlib

        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT u.id, u.username, u.is_admin, c.name as company_name
            FROM users u
            JOIN companies c ON c.id = u.company_id
            WHERE u.company_id = ? AND u.username = ? AND u.password_hash = ?
            """,
            (company_id, username, password_hash),
        )
        user = cur.fetchone()
        conn.close()

        if not user:
            messagebox.showerror("Login failed", "Invalid username or password for this company.")
            return

        self.current_company_id = company_id
        self.current_user = {
            "id": user["id"],
            "username": user["username"],
            "is_admin": bool(user["is_admin"]),
            "company_name": user["company_name"],
        }

        messagebox.showinfo(
            "Login successful",
            f"Welcome {self.current_user['username']}!"
            f"\nCompany: {self.current_user['company_name']}"
            f"\nRole: {'Admin' if self.current_user['is_admin'] else 'Staff'}",
        )

        self.show_page("Dashboard")


if __name__ == "__main__":
    # Ensure DB is initialized before app starts
    init_db()
    app = AccountingApp()
    app.mainloop()

