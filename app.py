"""Member 4: composition root - the one place where every object is created and connected."""
from dataclasses import dataclass
from pathlib import Path

from .controller import AppController
from .main_controller import MainController
from .member3_controllers import GuestController, ParkingController, ViolationController
from .member3_services import GuestService, ParkingService, ViolationService
from .member4_controllers import DashboardController, GateController, ReviewController
from .member4_repositories import SqliteVehicleAdminRepository
from .member4_services import (DashboardService, DataExporter, GateService, IntegratedVehicleService,
                               VehicleVerificationService)
from .phase3_controllers import (GateExtrasController, GuestPassController, NotificationController,
                                 ReportController, ReservationController)
from .phase3_repositories import (GateLogRepository, SqliteGuestPassRepository, SqliteNotificationRepository,
                                  SqliteReservationRepository)
from .phase3_services import GuestPassService, NotificationService, ReportService, ReservationService
from .permit_controller import PermitController
from .permit_service import PermitService
from .repositories import (SqliteBookingRepository, SqliteFineRepository, SqliteGuestRepository,
                           SqliteParkingSpaceRepository, SqlitePermitRepository, SqliteUserRepository,
                           SqliteViolationRepository, connect)
from .models import ParkingSpace
from .security import DocumentStore, FakeDirectory
from .services import AuthService
from .views import ConsoleView

DEMO_DIRECTORY = {"20250001": "student", "20250002": "student", "20250003": "student",
                  "90001": "staff", "90002": "staff"}
DEMO_SPACES = [("A-01", "Staff"), ("A-02", "Staff"), ("A-03", "Staff"),
               ("B-01", "Student"), ("B-02", "Student"), ("B-03", "Student"), ("G-01", "Guest"), ("G-02", "Guest")]


@dataclass
class App:
    """Everything built by build_app(); tests and main.py use this."""
    db: object
    view: object
    auth: AuthService
    users: object
    vehicle_repo: object
    permit_repo: object
    space_repo: object
    guest_repo: object
    booking_repo: object
    violation_repo: object
    fine_repo: object
    vehicle_service: IntegratedVehicleService
    permit_service: PermitService
    parking_service: ParkingService
    guest_service: GuestService
    violation_service: ViolationService
    verification: VehicleVerificationService
    gate: GateService
    dashboard: DashboardService
    exporter: DataExporter
    guest_pass_repo: object
    notifications: NotificationService
    reservations: ReservationService
    guest_passes: GuestPassService
    reports: ReportService
    controller: MainController


def seed_demo_data(app: App):
    """Demo accounts and parking spaces, created only when the database is empty."""
    if not app.users.get("admin"):
        app.auth.create_privileged("admin", "admin", "Parking Admin", "admin@uni.edu", "Admin@12345")
    if not app.users.get("security"):
        app.auth.create_privileged("security", "security", "Gate Officer", "security@uni.edu", "Security@12345")
    if not app.space_repo.all():
        for space_id, zone in DEMO_SPACES:
            app.space_repo.save(ParkingSpace(space_id=space_id, zone=zone))


def build_app(db_path="data/scppms.db", docs_folder="data/secure_docs", export_folder="data/export",
              view=None, directory=None, send_code=None, seed=True) -> App:
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    view = view or ConsoleView()
    db = connect(db_path)

    users = SqliteUserRepository(db)
    vehicle_repo = SqliteVehicleAdminRepository(db)
    permit_repo = SqlitePermitRepository(db)
    space_repo = SqliteParkingSpaceRepository(db)
    guest_repo = SqliteGuestRepository(db)
    booking_repo = SqliteBookingRepository(db)
    violation_repo = SqliteViolationRepository(db)
    fine_repo = SqliteFineRepository(db)

    send_code = send_code or (lambda email, code: view.show(f"[Simulated email to {email}] code: {code}"))
    auth = AuthService(users, directory or FakeDirectory(dict(DEMO_DIRECTORY)), send_code)

    reservation_repo = SqliteReservationRepository(db)
    pass_repo = SqliteGuestPassRepository(db)
    notifier = NotificationService(SqliteNotificationRepository(db), auth)

    permit_service = PermitService(permit_repo, users, vehicle_repo, auth, notifier)
    vehicle_service = IntegratedVehicleService(vehicle_repo, DocumentStore(docs_folder), auth, permit_repo)
    parking_service = ParkingService(space_repo, booking_repo, vehicle_repo, permit_service, auth)
    guest_service = GuestService(guest_repo, space_repo, booking_repo, auth)
    violation_service = ViolationService(violation_repo, fine_repo, users, vehicle_repo, auth, notifier)
    verification = VehicleVerificationService(vehicle_repo, auth)
    gate = GateService(vehicle_repo, permit_service, guest_repo, auth, pass_repo, GateLogRepository(db))
    dashboard = DashboardService(space_repo, vehicle_repo, permit_repo, guest_repo, violation_repo, fine_repo, auth)
    exporter = DataExporter(db, export_folder, auth)

    reservations = ReservationService(reservation_repo, space_repo, vehicle_repo, permit_service, auth, notifier)
    guest_passes = GuestPassService(pass_repo, auth, notifier)
    reports = ReportService(permit_repo, violation_repo, fine_repo, reservation_repo, space_repo, auth)
    extras = {"reservations": ReservationController(reservations, view),
              "passes": GuestPassController(guest_passes, view),
              "notifications": NotificationController(notifier, view),
              "reports": ReportController(reports, view),
              "gate": GateExtrasController(gate, view)}

    controller = MainController(
        view, auth,
        app=AppController(view, auth, vehicle_service),
        permits=PermitController(permit_service, view),
        parking=ParkingController(parking_service, view),
        guests=GuestController(guest_service, view),
        violations=ViolationController(violation_service, view),
        review=ReviewController(verification, violation_service, dashboard, view),
        dashboard=DashboardController(dashboard, exporter, parking_service, view),
        gate=GateController(gate, view),
        extras=extras,
    )
    app = App(db, view, auth, users, vehicle_repo, permit_repo, space_repo, guest_repo, booking_repo,
              violation_repo, fine_repo, vehicle_service, permit_service, parking_service, guest_service,
              violation_service, verification, gate, dashboard, exporter, pass_repo, notifier, reservations,
              guest_passes, reports, controller)
    if seed:
        seed_demo_data(app)
    return app
