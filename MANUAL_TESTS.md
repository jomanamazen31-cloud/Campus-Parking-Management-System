# Manual test plan (Member 4)

Start with a fresh database: delete the `data/` folder, then `python main.py`.
Fill the **FR** column from your Section 7.1 numbering and write Pass/Fail in **Result** while you run each test (these two columns are for the team to fill in; they were left blank on purpose).
For the licence photo, any real small `.png` / `.jpg` / `.pdf` file works.

| # | Feature | Steps | Expected | FR | Result |
|---|---|---|---|---|---|
| 1 | Register student | Register: `20250001`, name, email, password 8+ chars | "Registered as student" | | |
| 2 | Register unknown ID | Register: `99999999` | Rejected (no active record) | | |
| 3 | Short password | Register with password `abc` | Rejected | | |
| 4 | Login + wrong password lock | Wrong password 5 times, then correct one | Account locked | | |
| 5 | Admin 2FA | Login `admin` / `Admin@12345`, type the printed code | Admin menu | | |
| 6 | Wrong 2FA code | Login admin, type wrong code | "Wrong code" | | |
| 7 | Register vehicle | Student: My vehicles -> Register vehicle (`ABC 1234`, model, colour, photo) | Saved (Pending Verification) | | |
| 8 | Duplicate plate | Register `ABC 1234` again | Rejected | | |
| 9 | Bad licence file | Use a `.txt` file path | Rejected | | |
| 10 | Permit before verification | Student: request permit | "must be verified by an administrator" | | |
| 11 | Verify vehicle | Admin: Vehicles & permits -> Verify / reject vehicles -> vehicle ID, `v` | Vehicle verified | | |
| 12 | Request permit | Student: request permit (today -> a later date) | Submitted: Pending | | |
| 13 | Past start date | Request permit with a past start date | Rejected | | |
| 14 | Duplicate permit | Request a second permit for the same vehicle | Rejected | | |
| 15 | Park without approval | Student: Parking -> Park my vehicle | "valid, approved parking permit" error | | |
| 16 | Approve permit | Admin: Approve a permit (ID shown in pending list) | Approved | | |
| 17 | Park with approval | Student: Park my vehicle, space `B-01` | Booking active; space Occupied | | |
| 18 | View spaces | Any user: View available parking spaces | `B-01` no longer listed | | |
| 19 | Remove vehicle with permit | Student: Remove vehicle | Rejected (pending/active permit) | | |
| 20 | Release space | Admin: Parking spaces -> Release a space `B-01` | Space Available again | | |
| 21 | Add space / change status | Admin: add `C-01`; set it Unavailable | Not in available list | | |
| 22 | Guest registration | Before login: Guest registration (all fields, today's date) | Request submitted: Pending | | |
| 23 | Guest approve + check-in | Admin: Guests -> approve; assign space `G-01` | Guest Checked In; space Occupied | | |
| 24 | Gate check | Security: Gate check with `ABC 1234`, then guest plate, then unknown plate | ALLOW, ALLOW, DENY | | |
| 25 | Guest check-out | Security: Guest check-out | Space Available | | |
| 26 | Record violation | Security: Record a violation (student ID, plate, description, 150) | Violation + fine created | | |
| 27 | Pay fine | Student: Violations & fines -> Pay a fine | Fine paid | | |
| 28 | Pay twice | Pay the same fine again | Rejected | | |
| 29 | Appeal + approve | Student appeals a new violation; admin: Review appeals -> `y` | Violation approved; fine Waived | | |
| 30 | Dashboard | Admin: Dashboard summary | Numbers match what you did | | |
| 31 | Role separation | Student menu has no admin items; security menu has no permit/vehicle items | Correct | | |
| 32 | Export | Admin: Accounts & data -> Export data to JSON | 8 files in `data/export/`, no password hashes | | |
| 33 | Persistence | Exit, run again, login | Data still there | | |
| 34 | Invalid input | Type letters/empty for menu and numeric prompts | Message, no crash | | |
| 35 | Reserve a space | Student with approved permit: Parking -> Reserve a space, `B-01`, vehicle ID, tomorrow 09:00 -> 11:00 | Reservation created | | |
| 36 | Overlapping reservation | Reserve `B-01` tomorrow 10:00 -> 12:00 | Rejected "already reserved"; answer `n` to Try again | | |
| 37 | Cancel reservation | Parking -> Cancel a reservation | Canceled; slot can be booked again | | |
| 38 | Issue guest pass | Student: Guest passes -> Issue (name, plate, today -> tomorrow) | Pass + QR code shown | | |
| 39 | Pass limits | Issue a 4th active pass; issue a 5-day pass | Both rejected | | |
| 40 | Extend / cancel pass | Extend to 3 days total, then to 4; cancel a pass | 3 days OK, 4 rejected, cancel OK | | |
| 41 | Gate: low ANPR confidence | Security: Gate check (ANPR), valid plate, confidence `70` | DENY, "Scan the QR code" | | |
| 42 | Gate: QR fallback | Security: Gate check (QR), the pass QR code | ALLOW; wrong code DENY | | |
| 43 | Appeal window | Appeal a violation older than 7 days (change `recorded_date` in the DB) | Rejected | | |
| 44 | Notifications | Student: Notifications after permit approval | Message shown, marked read | | |
| 45 | Activity report | Admin: Accounts & data -> Activity report (date range) | Counts match what you did | | |
| 46 | Try again | Enter a bad value in any form, answer `y`, then a correct one | Form repeats and succeeds | | |
