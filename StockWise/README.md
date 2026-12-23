# StockWise Internal Inventory System

A fresh local-only Flask + SQLite inventory website. Its dark teal expandable sidebar follows the reference layout provided in the conversation.

## Separate project and database

- Database file: `data/stockwise_internal.db`
- This project does not use or modify the old `inventory.db`.
- Keep this folder structure intact when running the app.

## Main modules

- Home dashboard
- Purchase requisitions, PR approval, supplier quotations, purchase orders, PO approval, goods receiving, receiving report and Product Receive 360
- Store requisitions, approval-based issuing, stock ledger, product stock summary, inventory stock, manual Product In/Out and Issue Summary
- Consumption 360, archived product receiving and archived product issue reports
- Supplier list, employee list, product list, categories and low-stock alerts
- Security settings, user accounts/roles and organization information

## Run on Windows 11

1. Extract `StockWise_Internal_System.zip`.
2. Open the extracted folder in VS Code.
3. Open the VS Code terminal and run:

   ```powershell
   py -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   py app.py
   ```

4. Alternatively, double-click `start.bat` to create the virtual environment, install Flask and launch the app.
5. Visit `http://127.0.0.1:5000`.
6. On first launch, create your own administrator account. No default password is hard-coded.

## Recommended setup sequence

1. Set up Organization Info.
2. Add Product Categories.
3. Add Suppliers and Employees.
4. Add Products and their opening stock.
5. Submit and approve Purchase Requisitions.
6. Add supplier quotations and create a Purchase Order.
7. Approve the PO in PO List Admin.
8. Receive goods in PO Receive List. Each receipt updates stock and the ledger.
9. Submit a Store Requisition.
10. Approve it in Issue Approval List. Approval checks available stock, reduces the quantity and creates an OUT movement.

## Notes

- Purchase and store requisitions currently support one product line per request. The database is structured so multi-line forms can be added in a later stage.
- Product archival is a soft delete. A product can only be archived after its stock reaches zero; historical receiving and issue movements remain available in MIS reports.
- The initial roles are Admin, Purchase, Store, Employee and Viewer. In this first build, Admin-only restrictions are applied to Security Settings and Organization Info; a finer permission matrix can be added later.
- This is a local academic/project implementation, not a certified enterprise ERP. It binds to `127.0.0.1` only. For real organizational deployment, add HTTPS, automated backups, a detailed permission matrix, audit review and security testing.
- Bootstrap is loaded from a CDN, so the interface needs internet access for Bootstrap styling unless the assets are downloaded locally.

## Supplier quotation upgrade

The Supplier Quotation List now supports approved-PR linking, supplier quotation reference, quotation date, expiry date, delivery lead time, commercial terms, multiple product lines, item quantities, unit prices, automatic totals, and lowest-total indication for quotations against the same PR. On startup, the application adds the new quotation columns and quotation-item table to an existing database without deleting existing records.

**When updating an existing installation:** close the running StockWise app and make a backup copy of `data/stockwise_internal.db` before replacing the application files. Keep your existing `data` folder; do not replace it with a blank database. Then start the updated app so its startup migration can run.
