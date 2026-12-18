# SCPPMS - Smart Campus Parking & Permit Management System (Phase 3 prototype)

Console application in Python (MVC) with SQLite persistence. This is the **integrated** version:
Members 1-3 modules + Member 4 (menus, MainController, wiring, persistence, testing).

## Run
    pip install -r requirements.txt
    python main.py
    python -m unittest discover -s tests -v      # 64 automated tests

Demo accounts (created on first run; admin and security use a simulated 2FA code printed on screen):

| Role | ID | Password |
|---|---|---|
| Admin | `admin` | `Admin@12345` |
| Security officer | `security` | `Security@12345` |
| Student | register `20250001`, `20250002` or `20250003` | choose one (8+ chars) |
| Staff | register `90001` or `90002` | choose one (8+ chars) |

Eight demo parking spaces (A-01..A-03 staff, B-01..B-03 student, G-01..G-02 guest) are created when the database is empty.

## Folder structure
The team plan used `models/ controllers/ views/ data/ tests/`. The members already built one package, so the same layers live inside it (renaming would break everyone's imports):

| Layer / item | Location |
|---|---|
| Models (User, Student, Staff, Admin, SecurityOfficer, Vehicle, Permit, ParkingSpace, Guest, Booking, Violation, Fine) | `scppms/models.py` |
| Controllers | `scppms/controller.py` (M1), `permit_controller.py` (M2), `member3_controllers.py` (M3), `member4_controllers.py` + **`main_controller.py`** (M4) |
| Services (business rules) | `services.py`, `permit_service.py`, `member3_services.py`, `member4_services.py` |
| Views | `scppms/views/` : `console_view.py`, `main_menu.py`, `user_menu.py`, `admin_menu.py`, `security_menu.py`, `base_menu.py` |
| Persistence | `scppms/repositories.py`, `member4_repositories.py`, `phase3_repositories.py`, database file `data/scppms.db` |
| Wiring (composition root) | `scppms/app.py` |
| Entry point | `main.py` |
| Tests | `tests/` (`test_member1/2/3.py`, `test_integration.py`, `test_phase3_acceptance.py`) |

### Data persistence
SQLite (`data/scppms.db`) is used instead of one JSON file per entity. The brief allows it, and the members' repositories already use it (transactions, unique plate index, no half-written files).
The Admin menu has **Accounts & data -> Export data to JSON**, which writes `users.json, vehicles.json, permits.json, spaces.json, guests.json, bookings.json, violations.json, fines.json` to `data/export/` (password hashes and licence file names are never exported).

## How MVC is connected
```
 main.py -> build_app()  (scppms/app.py creates every object once and injects dependencies)
                |
   View  --  Menu classes (what to show)  <-- MainController (maps a menu choice to a controller method)
                                                   |
                         AppController / PermitController / ParkingController / GuestController /
                         ViolationController / ReviewController / DashboardController / GateController
                                                   |  (thin: ask the view, call one service)
                         AuthService / VehicleService / PermitService / ParkingService /
                         GuestService / ViolationService / VehicleVerificationService / GateService / DashboardService
                                                   |  (business rules)
                         Repository interfaces -> Sqlite repositories -> SQLite     Models (rules of one object)
```
- The **view** never contains business rules; it only prints and reads input.
- A **menu** only lists entries; the `MainController` decides which controller method runs.
- Controllers call **one service**; services hold the rules and raise `AppError`, which the main loop prints.

## Menus
Before login: Login, Register, View available parking spaces, Guest registration (guests have no account), Exit.
After login the menu depends on the role (student/staff, admin, security) and groups features into sub-menus.

## What Member 4 added to close gaps between modules
1. **Vehicle verification (admin)** - Member 2 requires a vehicle to be `Verified`, but nothing set that status. `VehicleVerificationService` + menu *Vehicles & permits -> Verify / reject vehicles*.
2. **Block removing a vehicle that has a pending/active permit** - left "for integration" by Member 1. Done in `IntegratedVehicleService` (a subclass of `VehicleService`, so Member 1's code is untouched).
3. **Gate check by plate** - `GateService` uses Member 2's `check_vehicle_permit` and Member 3's guest requests.
4. **Admin dashboard summary, guest/appeal lists, JSON export.**
5. **Security officer menu** (the role existed but had no screens).

## Phase 3 final review additions
Added after reviewing the team's zip against the Phase 2 design (see `docs/AUDIT_REPORT.md`):
1. **Reservations (FR8)** - date/time windows, overlap prevention, cancel (`ReservationService`, model `Reservation`).
2. **Guest passes issued by a Host (FR10/FR11)** - max 3 active, 1-3 days, QR code, extend and cancel as *normal* use cases (instructor note 1) (`GuestPassService`, model `GuestPass`).
3. **Gate rules (FR12)** - ANPR confidence of at least 85 %, otherwise QR fallback; every decision is written to `gate_log`.
4. **7-day appeal window** in `ViolationService.appeal_violation`.
5. **Notifications (FR15)** for permit decisions, violations, appeals, reservations and guest passes.
6. **Date-range activity report (FR16)**.
7. **Student / Staff methods** `allowed_zones()`, `permit_fee()`, `can_receive_designated_space()` (instructor note 2).
8. **"Try again?" prompt** after any failed action in the menus (instructor note 3).
State-change function names for the state diagrams (instructor note 4) are in `docs/STATE_TRANSITIONS.md`.

## SOLID / OOP evidence (for the discussion)
- **S**: one job per class (menus show, MainController routes, services decide, repositories store).
- **O**: a new role = a new `Menu` subclass + one entry in `MainController.menus`; `IntegratedVehicleService` extends instead of editing.
- **L**: `IntegratedVehicleService` works anywhere `VehicleService` is expected.
- **I**: small repository interfaces, one per entity.
- **D**: `MainController` and services receive their collaborators through constructors; only `app.py` knows the concrete classes.
- **Encapsulation**: state changes go through model methods (`Permit.approve`, `Fine.pay`, `ParkingSpace.occupy`).
- **Inheritance**: `User` -> `Student/Staff/Admin/SecurityOfficer`; `Menu` -> role menus.
- **Polymorphism**: `root_menu().choose()` works for every role; each role supplies its own `entries`.
- **Abstraction**: `Menu`, `User`, and the repository/directory interfaces are abstract classes.

## Known limits and findings
- Fixed at integration: `ParkingService.release_space` and `GuestService.check_out_guest` now require an admin or security officer at service level (they were only hidden in the menus).
- SIS/HR, email/2FA delivery and the gate hardware are simulated (out of scope in Phase 1).
- The database and encryption key are stored locally (prototype only).
- Booking history is stored but has no screen yet.
- **Not implemented (documented gaps):** parking lots with capacity (FR6), designated space for staff (FR9), account suspension (FR5), per-type fine definitions (fines are typed in by the officer), permit-fee payment, the 10-working-day appeal review deadline. Say so in the discussion; do not claim them.
- The demo admin/security passwords above are for the prototype only. The licence-encryption key sits next to the encrypted files (`key.bin`), so it protects against casual reading only.

See `MANUAL_TESTS.md` for the manual test plan.
