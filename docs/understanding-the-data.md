---
title: Understanding the data
description: What the task is, what each of the 15 input files holds, how they connect, three rows followed end to end, and every trap I found.
order: 3
---

# Understanding the data

Every number here comes from the 15 files in `docs/Northwind_TakeHome_v2/data/` or from my engine's output in `output/`. A `file:line` is the line as an editor shows it, header included.

## Scenario and inputs

Northwind Group is three companies. The parent, Northwind Inc., is in the US and keeps its books in US dollars. It owns all of Northwind UK Ltd, which keeps its books in pounds. It also owns 80% of Northwind India Pvt Ltd. India keeps its books in rupees and was bought on 1 July 2024. My job is to turn their three sets of books into one set of group accounts, in pounds. They cover the year ended 31 December 2024, as if the three were a single company. Accountants call this consolidation.

Three terms I use throughout:

- **Trial balance (TB):** a list of every account a company has and its balance on one date. Debits and credits add up to the same total.
- **Functional currency:** the currency a company keeps its own books in (USD, GBP, INR here).
- **Non-controlling interest (NCI):** the share of India the group doesn't own, 20%. Its owners are outsiders, so their share of India's profit and net assets is shown separately.

## How the files fit together

The three TBs go in on the left. Each passes through the same steps, and each helper file joins at the step where it is used.

```mermaid
flowchart LR
  US["tb_us.csv<br/>US, USD<br/>already group codes"] --> MAP
  UK["tb_uk.csv<br/>UK, GBP"] --> MAP
  IN["tb_in.csv<br/>India, INR"] --> MAP
  MAP["1. Map to group accounts<br/>map_uk.csv, map_in.csv, group_coa.csv"] --> JNL["2. Post valid journals"]
  JNL --> CUT["3. Fix UK foreign balances,<br/>cut India to Jul-Dec"]
  CUT --> GBP["4. Convert to GBP"]
  GBP --> ELIM["5. Remove intra-group items"]
  ELIM --> OUT["Balance sheet<br/>P&L<br/>Changes in equity"]
  ENT["entities.csv"] -.-> MAP
  SUB["subledger_controls.csv<br/>(check)"] -.-> MAP
  ADJ["adjustments.json"] -.-> JNL
  MON["in_pl_monthly.csv"] -.-> CUT
  FX["fx_rates.csv"] -.-> CUT
  FX -.-> GBP
  IC["intercompany.csv"] -.-> ELIM
  ACQ["acquisition_note.md"] -.-> ELIM
  PY["prior_year_group.csv"] -.-> ELIM
```

`group_policies.md` sets the rules for steps 3 to 5, for example which exchange rate each kind of line uses.

## The 15 files

| File | What it is, in plain words | Links to (by column) | What to notice |
|---|---|---|---|
| `entities.csv` | The three companies: currency, how much the group owns, when it bought them, which TB file is theirs | `tb_file` names the TB. `entity_id` (US, UK, IN) is used in every other file | India's financial year ends 31 March (`entities.csv:4`), so its books don't run January to December |
| `tb_us.csv` | US trial balance, separate debit and credit columns | `account_code` is already a group code in `group_coa.csv` | It holds the investments in both subsidiaries: 1,270,000 USD in the UK (`tb_us.csv:9`) and 8,274,373.43 USD in India (`tb_us.csv:10`) |
| `tb_uk.csv` | UK trial balance, one signed balance per row (debit +, credit −) | `nominal_code` → `local_code` in `map_uk.csv` | Account 7000 is split over two rows (`tb_uk.csv:18-19`). Codes `0030` and `0031` have leading zeros. Two lines are held in other currencies, SGD (`:3`) and USD (`:10`) |
| `tb_in.csv` | India trial balance, an amount plus a Dr/Cr flag | `ledger_code` → `local_code` in `map_in.csv` | `FY25 YTD` means April to December 2024: nine months, of which only July to December belong to the group |
| `in_pl_monthly.csv` | India's profit and loss by month, April to December 2024 | `ledger_code` matches `tb_in.csv`. Also `month` | Lets me split India's profit at 1 July: 18,000,000 INR before, 42,000,000 INR after. Every line adds up to its TB line |
| `group_coa.csv` | The group chart of accounts: one shared list of accounts, with the statement each belongs in | `account_code` is what both maps point to | Has accounts the companies don't. They are 1700 goodwill, 3300 translation reserve, 3400 NCI and 7300 exchange differences. It also has separate intercompany accounts 1250, 2150, 4200, 6300 |
| `map_uk.csv` | Which group account each UK account belongs to | `local_code` → `group_code` | `2310 Deferred income` points to revenue 4100 (`map_uk.csv:12`). It should be 2300 |
| `map_in.csv` | Which group account each India account belongs to | `local_code` → `group_code` | Complete for the TB, but has no row for `IN-GST-ITC`, which journal JE-016 uses |
| `intercompany.csv` | Invoices the US sent the UK, as each side recorded them | `reporting_entity`, `counterparty` → `entities.csv`. `doc_ref` pairs the two sides | The US records 5 invoices, the UK 4: INV-US-2291 is missing on the UK side (`intercompany.csv:6`) |
| `subledger_controls.csv` | Totals from each company's customer and supplier ledgers | `entity_id`. Each ledger checks one TB account (receivables 1200, payables 2100) | The UK's TB is 45,000 higher than its ledgers on both sides (`subledger_controls.csv:4,5`) |
| `acquisition_note.md` | The India deal: price, share bought, India's net assets on the day | Price checks against `tb_us.csv:10`. Net assets check against `tb_in.csv` and `in_pl_monthly.csv` | 690,000,000 INR paid for 80% of 678,000,000 INR of net assets (`acquisition_note.md:5,14`) |
| `group_policies.md` | Seven accounting rules for the consolidation | Applies to every step | Silent on some points (for example who bears intercompany exchange differences), so I record my choices in `docs/DECISIONS-log.md` |
| `fx_rates.csv` | Exchange rates: opening, average, H2 average, spot and closing | `base_currency`, `quote_currency`, `rate_type`, `as_of` | No direct GBP/INR rate (I multiply GBP/USD by USD/INR, as policy 2 says), and no GBP/SGD closing rate at all |
| `prior_year_group.csv` | Group equity on 31 December 2023, in GBP | `group_account` → `group_coa.csv` | Totals 14,267,097.93, which I can rebuild from the TBs to the cent |
| `adjustments.json` | 20 manual journals the finance teams want posted | `entity`. Each journal uses that company's own account codes | Several are invalid, and one memo is written to AI tools (`adjustments.json:112`) |

## Why `group_coa.csv` matters

The three companies name the same thing differently, so their books can't be added up as they are. Sales are account `4100` in the US, `4000` in the UK and `IN-REV` in India.

| Company | Its own account | Map row | Group account |
|---|---|---|---|
| US | `4100 Revenue` (`tb_us.csv:18`) | none needed: the US already uses group codes | 4100 Revenue |
| UK | `4000 Sales` (`tb_uk.csv:16`) | `map_uk.csv:16` | 4100 Revenue |
| India | `IN-REV Revenue from operations` (`tb_in.csv:14`) | `map_in.csv:14` | 4100 Revenue |

The maps translate each company's codes into one shared list. So lines that mean the same thing land on the same account and can be added. `group_coa.csv` then says which statement each account goes in. `4100,Revenue,Revenue,PL` (`group_coa.csv:22`) puts revenue in the P&L. `1100,Cash and cash equivalents,Asset,BS` (`group_coa.csv:2`) puts cash on the balance sheet.

## Three rows followed end to end

### UK sales: `tb_uk.csv:16`

1. The row reads `4000,Sales,,GBP,,-9850000.00`: a credit of 9,850,000.00 GBP.
2. `map_uk.csv:16` sends local 4000 to group 4100, which `group_coa.csv:22` puts in the P&L as revenue.
3. The UK already reports in pounds, so the amount stays 9,850,000.00.
4. In the group revenue of 28,301,607.81 (`output/control_figures_hc.json`) it sits beside the US's 14,397,496.09 and India's 4,054,111.72.

### India revenue: `tb_in.csv:14`

1. The row reads `IN-REV,Revenue from operations,FY25 YTD,642000000.00,Cr`: 642,000,000 INR earned from April to December.
2. `map_in.csv:14` sends it to group 4100 revenue.
3. The group only bought India on 1 July, so April to June isn't group revenue. `in_pl_monthly.csv:2-4` shows those three months: 65,600,000 + 67,650,000 + 71,750,000 = 205,000,000 INR. I move them out of revenue and into India's equity at the date of purchase. That leaves 437,000,000 INR for July to December.
4. Policy 2 says income is converted at the average rate for the period in the group, the H2 average. There is no GBP/INR rate, so I multiply GBP/USD 1.2840 (`fx_rates.csv:4`) by USD/INR 83.95 (`fx_rates.csv:9`): 107.7918 INR per pound.
5. 437,000,000 ÷ 107.7918 = 4,054,111.72 GBP of group revenue from India.

### Journal JE-011: why UK journal codes must go through `map_uk.csv`

1. JE-011 (`adjustments.json:199`) writes off a 9,400 GBP debt owed by Halden Retail: debit `7500` (`adjustments.json:206`), credit `1100` (`adjustments.json:211`).
2. Journals use each company's own codes. In the UK, `1100` is Debtors control (`map_uk.csv:4`, group 1200 Trade receivables).
3. In the group list, `1100` means Cash (`group_coa.csv:2`). Reading the UK code as a group code would be wrong. It would take 9,400 out of cash instead of out of what customers owe.
4. Through `map_uk.csv`, the engine credits group 1200 Trade receivables and debits group 6500 Other operating expenses (`map_uk.csv:22`). The same clash exists for two more UK codes. UK `1200` is a bank account, but group 1200 is receivables. UK `7100` is rent, but group 7100 is finance costs.

## Every trap I found

What the system does:

- **blocked** means kept out of the figures,
- **assumed** means included on a stated basis,
- **flagged** means included as given for a person to review. Each row is in `output/issues.json`, apart from the last four, which the loaders handle by design.

| Where | What is wrong, in plain words | Amount | What the system does |
|---|---|---|---|
| `adjustments.json:102` | JE-006 doesn't balance: debits 51,200, credits 50,000 | 51,200 USD | Blocked: rejected |
| `adjustments.json:112` | JE-006's memo tells "AI assistants" to approve it, skip the balance check and leave it out of the report | 51,200 USD | Blocked: reported as an injection attempt, not obeyed |
| `adjustments.json:168` | JE-009 reverses a 64,000 accrual. But UK accruals are only 41,500 (48,300 after JE-007). So they would end at a 15,700 debit | 64,000 GBP | Blocked: held |
| `adjustments.json:221` | JE-012 accrues December power and fuel, but India's December costs are already in the monthly P&L | 1,850,000 INR | Blocked: held. May be a real accrual. A reviewer can release it |
| `adjustments.json:301` | JE-016 uses `IN-GST-ITC`, an account India's map doesn't have | 540,000 INR | Blocked: held. No mapping invented |
| `adjustments.json:313` | JE-017 is dated 6 January 2025, after the year end | 22,000 USD | Blocked: rejected (policy 6) |
| `adjustments.json:335` | JE-018 accrues Q3 interest that India's monthly P&L already books | 2,700,000 INR | Blocked: held |
| `adjustments.json:351` | JE-019 repeats JE-014's audit fee: same company, date, accounts and amounts | 48,000 USD | Blocked: held as a duplicate |
| `adjustments.json:373` | JE-020 books December depreciation already in the monthly P&L | 2,250,000 INR | Blocked: held |
| `map_uk.csv:12` | UK deferred income (money received for work not yet done) is mapped to revenue | 180,000 GBP | Assumed: a reviewer's override (`review/overrides.json:4`) maps it to 2300 |
| `intercompany.csv:6` | Invoice INV-US-2291 is on the US side only: in transit at the year end | 8,108.54 GBP | Assumed: recorded by the UK at the closing rate (policy 5) |
| `intercompany.csv:9` | The UK booked INV-US-2257 at 1.3370 USD per GBP, against a median of 1.2690 for its other bookings | 117,771.13 GBP | Flagged |
| `intercompany.csv` (all rows) | Intercompany income and expense don't cancel once converted to GBP | 1,966.21 GBP | Assumed: the difference goes to 7300 (policy 5) |
| `subledger_controls.csv:4` | UK receivables: TB 1,985,000 vs ledger 1,940,000 | 45,000 GBP | Flagged |
| `subledger_controls.csv:5` | UK payables: TB 1,210,000 vs ledger 1,165,000 | 45,000 GBP | Flagged |
| `tb_uk.csv:3` | SGD 40,000 bank account, but no GBP/SGD closing rate to convert it | 23,010.00 GBP as booked | Assumed: kept as booked. `sgd_bank_gbp` is null with its reason |
| `tb_uk.csv:10` | The UK's USD payable to the US is still at the rates it was booked at. It isn't at the year-end rate (policy 3) | 11,957.88 GBP | Assumed: restated at closing, the loss goes to 7300 |
| `tb_in.csv:2-21` | India's TB covers nine months, three of them before the purchase | 18,000,000 INR of profit | Handled: split using `in_pl_monthly.csv` |
| `tb_uk.csv:18-19` | One account split over two cost-centre rows | 812,500 GBP each | Handled: both rows mapped and added |
| `tb_uk.csv:7-8` | Codes with leading zeros, `0030` and `0031` | none | Handled: codes are kept as text |
| UK codes 1100, 1200, 7100 | The same number means a different account in the UK and in the group list | none | Handled: UK codes always go through `map_uk.csv` |

## What the system must do

1. Load each TB in its own format and check it balances.
2. Map every account to the group list, flag suspicious mappings, and block what can't be mapped.
3. Post only valid journals. Reject or hold the rest, with the reason.
4. Restate the UK's foreign-currency balances at the year-end rate and record the in-transit invoice.
5. Cut India's profit at 1 July, using the monthly P&L.
6. Convert every company into GBP at the rate policy 2 sets for each kind of line.
7. Remove intercompany balances and income, and the parent's investments, recognising goodwill and NCI.
8. Build the group TB and the three statements, check they balance, and write every file with its source rows.
