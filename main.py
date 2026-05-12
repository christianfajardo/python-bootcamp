"""
PCB Manufacturing Management System
====================================
A practical demo applying all key Python concepts from the bootcamp:
  Section 1  - Variables & Types
  Section 2  - Control Flow
  Section 3  - Functions (*args, **kwargs, closures, HOFs)
  Section 4  - Data Structures (list, dict, tuple, set)
  Section 5  - Error Handling (custom exceptions, context managers)
  Section 6  - Classes & OOP (inheritance, dataclasses, @classmethod)
  Section 7  - List Comprehensions (list, dict, set, generator)
  Section 8  - Modules & Imports (json, pathlib, datetime)
  Section 9  - Async / Await (asyncio.gather, async context managers)
  Section 10 - Advanced Features (decorators, generators, zip/enumerate)
  Section 11 - Visualization (matplotlib bar, line, pie charts)
"""

import asyncio
import json
import random
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Generator, List, Optional


# =============================================================================
# SECTION 1 — Variables & Types
# =============================================================================

FACILITY_NAME: str  = "ChipForge PCB Manufacturing"
MAX_BOARD_SIZE: float = 600.0       # mm
MIN_BOARD_SIZE: float = 10.0        # mm
COPPER_LAYERS_SUPPORTED: tuple = (1, 2, 4, 6, 8)  # immutable spec list
VALID_MATERIALS: set   = {"FR4", "Rogers", "Aluminum", "Polyimide"}
TAX_RATE: float        = 0.0875


# =============================================================================
# SECTION 5 — Custom Exceptions  (defined early so all classes can use them)
# =============================================================================

class PCBValidationError(Exception):
    """Raised when a PCB spec fails validation."""
    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(f"[Validation] '{field}': {message}")

class ComponentStockError(Exception):
    """Raised when a component is out of stock."""
    pass

class ManufacturingError(Exception):
    """Raised when a manufacturing step fails."""
    pass


# =============================================================================
# SECTION 10 — Decorators
# =============================================================================

def timer(func):
    """Log how long a function takes — like Express middleware for timing."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        print(f"  ⏱  {func.__name__}() completed in {elapsed:.4f}s")
        return result
    return wrapper


def log_step(label: str):
    """Decorator factory — attach a production-step label to any function."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            print(f"\n{'─'*55}")
            print(f"  ▶  {label}")
            print(f"{'─'*55}")
            return func(*args, **kwargs)
        return wrapper
    return decorator


# =============================================================================
# SECTION 10 — Generator: infinite PCB order ID sequence
# =============================================================================

def order_id_generator(prefix: str = "ORD") -> Generator[str, None, None]:
    """Yield sequential order IDs lazily — never loads them all into memory."""
    n = 1
    while True:
        yield f"{prefix}-{n:05d}"
        n += 1

_id_gen = order_id_generator("PCB")


# =============================================================================
# SECTION 6 — Dataclasses (Section 6 concept applied)
# =============================================================================

@dataclass
class Component:
    """Represents a single component used on the PCB."""
    name:       str
    ref_des:    str           # e.g. "C1", "R3", "U7"
    package:    str           # e.g. "0402", "SOIC-8"
    quantity:   int
    unit_cost:  float
    in_stock:   bool = True

    @property
    def line_cost(self) -> float:
        return self.quantity * self.unit_cost

    def __str__(self) -> str:
        stock_flag = "✓" if self.in_stock else "✗"
        return (f"[{stock_flag}] {self.ref_des:4s}  {self.name:<22s} "
                f"x{self.quantity:>3}  ${self.line_cost:>7.2f}")


@dataclass
class PCBOrder:
    """A PCB fabrication order — the core domain object."""
    customer:      str
    material:      str
    width_mm:      float
    height_mm:     float
    copper_layers: int
    quantity:      int
    components:    List[Component] = field(default_factory=list)
    order_id:      str             = field(default_factory=lambda: next(_id_gen))
    created_at:    datetime        = field(default_factory=datetime.now)
    status:        str             = "pending"

    # ── Section 2: Control Flow ──────────────────────────────────────────────
    def validate(self) -> None:
        """Validate board specs, raising PCBValidationError on failure."""
        if self.material not in VALID_MATERIALS:
            raise PCBValidationError(
                "material",
                f"'{self.material}' is not supported. Choose from {VALID_MATERIALS}"
            )
        if not (MIN_BOARD_SIZE <= self.width_mm <= MAX_BOARD_SIZE):
            raise PCBValidationError(
                "width_mm",
                f"{self.width_mm}mm is out of range [{MIN_BOARD_SIZE}, {MAX_BOARD_SIZE}]"
            )
        if not (MIN_BOARD_SIZE <= self.height_mm <= MAX_BOARD_SIZE):
            raise PCBValidationError(
                "height_mm",
                f"{self.height_mm}mm is out of range [{MIN_BOARD_SIZE}, {MAX_BOARD_SIZE}]"
            )
        if self.copper_layers not in COPPER_LAYERS_SUPPORTED:
            raise PCBValidationError(
                "copper_layers",
                f"{self.copper_layers}L not supported. Options: {COPPER_LAYERS_SUPPORTED}"
            )
        if self.quantity < 1:
            raise PCBValidationError("quantity", "Must order at least 1 board")

        # Check component stock
        out_of_stock = [c.name for c in self.components if not c.in_stock]
        if out_of_stock:
            raise ComponentStockError(
                f"Components out of stock: {', '.join(out_of_stock)}"
            )

    # ── Section 3: Functions & Properties ───────────────────────────────────
    @property
    def area_cm2(self) -> float:
        return (self.width_mm / 10) * (self.height_mm / 10)

    @property
    def fab_cost_per_board(self) -> float:
        """Base fabrication cost: area × layer multiplier × material factor."""
        layer_mult     = {1: 1.0, 2: 1.4, 4: 2.2, 6: 3.5, 8: 5.0}
        material_price = {"FR4": 0.08, "Rogers": 0.35, "Aluminum": 0.12, "Polyimide": 0.28}
        return round(self.area_cm2 * layer_mult[self.copper_layers]
                     * material_price[self.material], 4)

    @property
    def bom_cost_per_board(self) -> float:
        return round(sum(c.line_cost for c in self.components), 4)

    @property
    def total_order_cost(self) -> float:
        subtotal = (self.fab_cost_per_board + self.bom_cost_per_board) * self.quantity
        return round(subtotal * (1 + TAX_RATE), 2)

    # ── Section 6: classmethod ───────────────────────────────────────────────
    @classmethod
    def quick_proto(cls, customer: str) -> "PCBOrder":
        """Factory: 2-layer FR4 prototype with no components."""
        return cls(
            customer=customer, material="FR4",
            width_mm=100.0,    height_mm=80.0,
            copper_layers=2,   quantity=5
        )

    def __repr__(self) -> str:
        return f"PCBOrder(id={self.order_id}, customer={self.customer!r}, status={self.status!r})"


# =============================================================================
# SECTION 6 — Inheritance
# =============================================================================

class FlexPCBOrder(PCBOrder):
    """Flex PCB orders — Polyimide only, with a bend-radius constraint."""

    def __init__(self, customer: str, width_mm: float, height_mm: float,
                 copper_layers: int, quantity: int,
                 min_bend_radius_mm: float = 5.0, **kwargs):
        super().__init__(
            customer=customer, material="Polyimide",
            width_mm=width_mm, height_mm=height_mm,
            copper_layers=copper_layers, quantity=quantity, **kwargs
        )
        self.min_bend_radius_mm = min_bend_radius_mm

    def validate(self) -> None:
        super().validate()
        if self.min_bend_radius_mm < 1.0:
            raise PCBValidationError(
                "min_bend_radius_mm",
                "Minimum bend radius for Polyimide is 1.0 mm"
            )

    def __repr__(self) -> str:
        return (f"FlexPCBOrder(id={self.order_id}, "
                f"bend_r={self.min_bend_radius_mm}mm, status={self.status!r})")


# =============================================================================
# SECTION 5 — Context Manager: production lock
# =============================================================================

@contextmanager
def production_lock(order_id: str):
    """Simulate acquiring / releasing a machine slot for an order."""
    print(f"  🔒 Acquiring production slot for {order_id}...")
    try:
        yield
    except ManufacturingError as e:
        print(f"  ⚠  Manufacturing error on {order_id}: {e}")
        raise
    finally:
        print(f"  🔓 Released production slot for {order_id}")


# =============================================================================
# SECTION 9 — Async manufacturing pipeline
# =============================================================================

async def drill_vias(order_id: str, layers: int) -> str:
    delay = 0.05 * layers
    await asyncio.sleep(delay)
    return f"{order_id}: drilling complete ({layers}L, {delay:.2f}s)"

async def apply_solder_mask(order_id: str) -> str:
    await asyncio.sleep(0.04)
    return f"{order_id}: solder mask applied"

async def silkscreen(order_id: str) -> str:
    await asyncio.sleep(0.03)
    return f"{order_id}: silkscreen printed"

async def electrical_test(order_id: str, fail_rate: float = 0.1) -> str:
    await asyncio.sleep(0.06)
    if random.random() < fail_rate:
        raise ManufacturingError(f"Electrical test FAILED for {order_id}")
    return f"{order_id}: electrical test PASSED ✓"

async def run_manufacturing_pipeline(order: PCBOrder) -> dict:
    """
    Run all PCB fabrication steps concurrently — like Promise.all().
    Returns a summary dict with step results and timing.
    """
    start = time.perf_counter()

    # Drilling must finish before later steps, but mask/silk can run in parallel
    drill_result = await drill_vias(order.order_id, order.copper_layers)

    # Run remaining steps in parallel (asyncio.gather == Promise.all)
    mask_result, silk_result, test_result = await asyncio.gather(
        apply_solder_mask(order.order_id),
        silkscreen(order.order_id),
        electrical_test(order.order_id),
        return_exceptions=True       # like Promise.allSettled
    )

    elapsed = round(time.perf_counter() - start, 4)
    results = [drill_result, mask_result, silk_result, test_result]

    passed = all(not isinstance(r, Exception) for r in results)
    order.status = "complete" if passed else "failed"

    return {
        "order_id": order.order_id,
        "status":   order.status,
        "elapsed_s": elapsed,
        "steps":    [str(r) for r in results],
    }


# =============================================================================
# SECTION 3 — Utility functions (*args, **kwargs, closures)
# =============================================================================

def make_cost_formatter(currency: str = "USD", symbol: str = "$"):
    """Closure — captures currency context, returns a formatter function."""
    def fmt(amount: float) -> str:
        return f"{symbol}{amount:,.2f} {currency}"
    return fmt

fmt_usd = make_cost_formatter()


def summarize_orders(*orders: PCBOrder, **options) -> dict:
    """
    Accept any number of orders + named options.
    Applies: *args, **kwargs, list comprehension, dict comprehension, set.
    """
    verbose: bool = options.get("verbose", False)

    # Section 7: list + dict + set comprehensions
    total_revenue = sum(o.total_order_cost for o in orders)
    by_material   = {
        mat: [o for o in orders if o.material == mat]
        for mat in {o.material for o in orders}   # set comprehension for unique mats
    }
    statuses = {o.status for o in orders}          # set of unique statuses

    if verbose:
        for mat, mat_orders in by_material.items():
            print(f"  {mat}: {len(mat_orders)} order(s)")

    return {
        "order_count":    len(orders),
        "total_revenue":  total_revenue,
        "materials_used": sorted(by_material.keys()),
        "statuses":       sorted(statuses),
        "avg_cost":       round(total_revenue / len(orders), 2) if orders else 0,
    }


# =============================================================================
# SECTION 11 — Visualization
# =============================================================================

def plot_production_dashboard(orders: List[PCBOrder]) -> None:
    """Render a 3-panel production dashboard using matplotlib."""
    try:
        import matplotlib.pyplot as plt
        import matplotlib.gridspec as gridspec
        import numpy as np
    except ImportError:
        print("  ⚠  matplotlib not installed — skipping visualization.")
        return

    random.seed(42)

    fig = plt.figure(figsize=(16, 10))
    fig.patch.set_facecolor("#f0f4f8")
    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.45, wspace=0.35)

    COLORS = ["#2563eb", "#16a34a", "#dc2626", "#d97706", "#7c3aed"]

    # ── Chart 1: Orders by material (bar) ────────────────────────────────────
    ax1 = fig.add_subplot(gs[0, 0])
    material_counts: dict = {}
    for o in orders:
        material_counts[o.material] = material_counts.get(o.material, 0) + 1

    mats   = list(material_counts.keys())
    counts = list(material_counts.values())
    bars   = ax1.bar(mats, counts, color=COLORS[:len(mats)], edgecolor="white",
                     linewidth=1.5)
    ax1.bar_label(bars, padding=3, fontsize=10, fontweight="bold")
    ax1.set_title("Orders by Material", fontweight="bold")
    ax1.set_ylabel("Order Count")
    ax1.set_facecolor("#fafafa")
    ax1.spines[["top", "right"]].set_visible(False)

    # ── Chart 2: Revenue by material (horizontal bar) ────────────────────────
    ax2 = fig.add_subplot(gs[0, 1])
    rev_by_mat = {m: 0.0 for m in mats}
    for o in orders:
        rev_by_mat[o.material] += o.total_order_cost

    y_pos  = np.arange(len(mats))
    h_bars = ax2.barh(y_pos, [rev_by_mat[m] for m in mats],
                      color=COLORS[:len(mats)], edgecolor="white", linewidth=1.5)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(mats)
    ax2.set_title("Revenue by Material", fontweight="bold")
    ax2.set_xlabel("USD ($)")
    ax2.set_facecolor("#fafafa")
    ax2.spines[["top", "right"]].set_visible(False)
    for bar, val in zip(h_bars, [rev_by_mat[m] for m in mats]):
        ax2.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height()/2,
                 f"${val:,.0f}", va="center", fontsize=8)

    # ── Chart 3: Order status pie ─────────────────────────────────────────────
    ax3 = fig.add_subplot(gs[0, 2])
    status_counts: dict = {}
    for o in orders:
        status_counts[o.status] = status_counts.get(o.status, 0) + 1

    status_colors = {"complete": "#16a34a", "pending": "#d97706", "failed": "#dc2626"}
    pie_colors    = [status_colors.get(s, "#6b7280") for s in status_counts]
    wedges, texts, autotexts = ax3.pie(
        status_counts.values(), labels=status_counts.keys(),
        colors=pie_colors, autopct="%1.0f%%",
        startangle=140, pctdistance=0.75,
        wedgeprops={"edgecolor": "white", "linewidth": 2}
    )
    for t in autotexts:
        t.set_fontsize(10)
        t.set_fontweight("bold")
    ax3.set_title("Order Status", fontweight="bold")

    # ── Chart 4: Layer count distribution ────────────────────────────────────
    ax4 = fig.add_subplot(gs[1, 0])
    layer_counts: dict = {}
    for o in orders:
        lbl = f"{o.copper_layers}L"
        layer_counts[lbl] = layer_counts.get(lbl, 0) + 1

    lbls   = sorted(layer_counts.keys())
    vals   = [layer_counts[l] for l in lbls]
    ax4.bar(lbls, vals, color="#7c3aed", edgecolor="white", linewidth=1.5)
    ax4.set_title("Orders by Layer Count", fontweight="bold")
    ax4.set_ylabel("Count")
    ax4.set_facecolor("#fafafa")
    ax4.spines[["top", "right"]].set_visible(False)

    # ── Chart 5: Simulated daily throughput line chart ────────────────────────
    ax5 = fig.add_subplot(gs[1, 1:])
    days  = [datetime.now() - timedelta(days=i) for i in range(13, -1, -1)]
    fab   = [random.randint(12, 35) for _ in days]
    asm   = [random.randint(8,  28) for _ in days]
    tested = [random.randint(5, 25) for _ in days]
    day_labels = [d.strftime("%b %d") for d in days]

    ax5.plot(day_labels, fab,    "o-",  color="#2563eb", lw=2, ms=5, label="Fabrication")
    ax5.plot(day_labels, asm,    "s--", color="#16a34a", lw=2, ms=5, label="Assembly")
    ax5.plot(day_labels, tested, "^:", color="#d97706",  lw=2, ms=5, label="Tested")
    ax5.fill_between(day_labels, 0, fab, alpha=0.07, color="#2563eb")
    ax5.set_title("14-Day Production Throughput (boards/day)", fontweight="bold")
    ax5.set_ylabel("Boards Completed")
    ax5.set_xticks(range(0, len(day_labels), 2))
    ax5.set_xticklabels(day_labels[::2], rotation=30, ha="right", fontsize=8)
    ax5.legend(fontsize=9)
    ax5.set_facecolor("#fafafa")
    ax5.spines[["top", "right"]].set_visible(False)
    ax5.grid(axis="y", alpha=0.3, linestyle="--")

    fig.suptitle(
        f"{FACILITY_NAME} — Production Dashboard  "
        f"({datetime.now().strftime('%Y-%m-%d')})",
        fontsize=14, fontweight="bold", y=1.01
    )
    plt.savefig("/sessions/adoring-lucid-rubin/mnt/python-bootcamp/dashboard.png",
                dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    print("  📊  Dashboard saved → dashboard.png")
    plt.show()


# =============================================================================
# SECTION 8 — Export order report to JSON (Modules & Imports)
# =============================================================================

def export_report(orders: List[PCBOrder], path: Path) -> None:
    """Serialize orders to JSON using pathlib + json module."""
    records = [
        {
            "order_id":      o.order_id,
            "customer":      o.customer,
            "material":      o.material,
            "layers":        o.copper_layers,
            "qty":           o.quantity,
            "area_cm2":      o.area_cm2,
            "fab_cost":      o.fab_cost_per_board,
            "bom_cost":      o.bom_cost_per_board,
            "total":         o.total_order_cost,
            "status":        o.status,
            "created_at":    o.created_at.isoformat(),
        }
        for o in orders      # Section 7: list comprehension!
    ]
    path.write_text(json.dumps({"facility": FACILITY_NAME, "orders": records}, indent=2))
    print(f"  📄  Report saved → {path.name}")


# =============================================================================
# MAIN — orchestrates everything
# =============================================================================

@log_step("ChipForge PCB Manufacturing — System Boot")
@timer
def build_sample_orders() -> List[PCBOrder]:
    """Create a realistic mix of PCB orders with components."""

    # ── Build component libraries ────────────────────────────────────────────
    passives = [
        Component("100nF Decoupling Cap", "C1",  "0402", 48, 0.015),
        Component("10µF Bulk Cap",         "C2",  "0805", 12, 0.045),
        Component("10kΩ Pull-up",          "R1",  "0402", 20, 0.008),
        Component("100Ω Series Res",       "R2",  "0402", 16, 0.008),
        Component("Green LED",             "LED1","0603",  4, 0.12),
    ]
    ics = [
        Component("STM32F411 MCU",         "U1",  "LQFP-64",  1, 4.75),
        Component("LDO 3.3V Regulator",   "U2",  "SOT-23-5", 2, 0.55),
        Component("USB-C ESD Protect",    "U3",  "SOT-363",  1, 0.38),
    ]
    connectors = [
        Component("USB-C 2.0 Receptacle", "J1",  "USB-C",    1, 0.65),
        Component("10-pin SWD Header",    "J2",  "2.54mm",   1, 0.18, in_stock=False),
    ]

    orders: List[PCBOrder] = []

    # Order 1 — Standard 4-layer board
    o1 = PCBOrder(
        customer="Apex Robotics", material="FR4",
        width_mm=120.0, height_mm=85.0,
        copper_layers=4, quantity=50,
        components=passives + ics[:2]
    )

    # Order 2 — Rogers high-frequency RF board
    o2 = PCBOrder(
        customer="RF Dynamics LLC", material="Rogers",
        width_mm=60.0, height_mm=40.0,
        copper_layers=2, quantity=20,
        components=[
            Component("SMA Edge Connector", "J1", "SMA", 2, 1.85),
            Component("MMIC Amp",            "U1", "SOT-86", 1, 8.20),
        ]
    )

    # Order 3 — Quick prototype via classmethod factory
    o3 = PCBOrder.quick_proto("Self Proto Lab")
    o3.components = passives[:3]

    # Order 4 — Flex PCB (Polyimide, inherited class)
    o4 = FlexPCBOrder(
        customer="WearableCo", width_mm=80.0, height_mm=30.0,
        copper_layers=2, quantity=100,
        min_bend_radius_mm=3.0
    )
    o4.components = [
        Component("IMU (6-axis)",   "U1", "LGA-14", 1, 3.40),
        Component("1µF Cap",        "C1", "0201",   6, 0.012),
    ]

    # Order 5 — High-density 8-layer with out-of-stock component (will fail validation)
    o5 = PCBOrder(
        customer="AeroSys", material="FR4",
        width_mm=200.0, height_mm=150.0,
        copper_layers=8, quantity=10,
        components=passives + ics + connectors   # J2 is out-of-stock!
    )

    # Order 6 — Aluminum PCB for LEDs
    o6 = PCBOrder(
        customer="BrightLight Solutions", material="Aluminum",
        width_mm=160.0, height_mm=50.0,
        copper_layers=1, quantity=200,
        components=[
            Component("10W LED Module",  "LED1", "Star", 6, 0.95),
            Component("Thermal Pad",     "TP1",  "N/A",  6, 0.10),
        ]
    )

    return [o1, o2, o3, o4, o5, o6]


@log_step("Order Validation")
def validate_all(orders: List[PCBOrder]) -> List[PCBOrder]:
    """
    Section 2 (control flow) + Section 5 (error handling).
    Returns only valid orders.
    """
    valid: List[PCBOrder] = []

    for i, order in enumerate(orders, start=1):         # Section 10: enumerate
        try:
            order.validate()
            order.status = "validated"
            valid.append(order)
            print(f"  ✓  [{i}] {order.order_id}  {order.customer}")
        except (PCBValidationError, ComponentStockError) as e:
            order.status = "rejected"
            print(f"  ✗  [{i}] {order.order_id}  {order.customer}  →  {e}")

    print(f"\n  {len(valid)}/{len(orders)} orders passed validation.")
    return valid


@log_step("BOM & Cost Summary")
def print_bom_summary(orders: List[PCBOrder]) -> None:
    """
    Section 4 (data structures) + Section 7 (comprehensions).
    """
    # Section 7: filter comprehension — only orders with components
    orders_with_bom = [o for o in orders if o.components]

    # Section 4: dict comprehension — component usage across all orders
    all_components = [c for o in orders_with_bom for c in o.components]
    usage_by_pkg: dict = {}
    for c in all_components:
        usage_by_pkg[c.package] = usage_by_pkg.get(c.package, 0) + c.quantity

    # Section 4: set of unique packages
    unique_packages: set = {c.package for c in all_components}

    print(f"  Unique component packages: {sorted(unique_packages)}\n")

    for order in orders_with_bom:
        print(f"  ┌─ {order.order_id}  {order.customer}")
        for comp in order.components:
            print(f"  │   {comp}")
        print(f"  │")
        print(f"  │   Fab cost/board : {fmt_usd(order.fab_cost_per_board)}")
        print(f"  │   BOM cost/board : {fmt_usd(order.bom_cost_per_board)}")
        print(f"  │   Qty            : {order.quantity} boards")
        print(f"  └─  Total w/ tax   : {fmt_usd(order.total_order_cost)}")
        print()


@log_step("Async Manufacturing Pipeline")
def run_async_manufacturing(orders: List[PCBOrder]) -> List[dict]:
    """
    Section 9: async/await — fabricate all boards concurrently.
    """
    async def pipeline():
        tasks = [run_manufacturing_pipeline(o) for o in orders]
        return await asyncio.gather(*tasks, return_exceptions=True)

    results = asyncio.run(pipeline())

    # Section 2: control flow with for/else
    for result in results:
        if isinstance(result, Exception):
            print(f"  ⚠  Exception: {result}")
        else:
            status_icon = "✓" if result["status"] == "complete" else "✗"
            print(f"  {status_icon}  {result['order_id']}  "
                  f"[{result['status']}]  {result['elapsed_s']:.3f}s")

    return [r for r in results if isinstance(r, dict)]


@log_step("Order Summary Report")
def print_summary(orders: List[PCBOrder]) -> None:
    """Section 3: *args + **kwargs passed to summarize_orders."""
    summary = summarize_orders(*orders, verbose=True)

    print(f"\n  {'─'*40}")
    print(f"  Orders processed : {summary['order_count']}")
    print(f"  Materials used   : {', '.join(summary['materials_used'])}")
    print(f"  Statuses         : {', '.join(summary['statuses'])}")
    print(f"  Avg order cost   : {fmt_usd(summary['avg_cost'])}")
    print(f"  Total revenue    : {fmt_usd(summary['total_revenue'])}")
    print(f"  {'─'*40}")

    # Section 7: generator expression — total boards being manufactured
    total_boards = sum(o.quantity for o in orders if o.status == "complete")
    print(f"  Boards in production: {total_boards:,}")


# =============================================================================
# Entry point
# =============================================================================

if __name__ == "__main__":
    print(f"\n{'═'*55}")
    print(f"  {FACILITY_NAME}")
    print(f"  {datetime.now().strftime('%A, %B %d %Y  %H:%M:%S')}")
    print(f"{'═'*55}\n")

    # 1. Build orders
    all_orders = build_sample_orders()

    # 2. Validate
    valid_orders = validate_all(all_orders)

    # 3. BOM & cost breakdown
    print_bom_summary(valid_orders)

    # 4. Run manufacturing pipeline (async)
    mfg_results = run_async_manufacturing(valid_orders)

    # 5. Summary
    print_summary(valid_orders)

    # 6. Export JSON report  (Section 8: pathlib + json)
    print(f"\n{'─'*55}")
    print("  ▶  Exporting Report & Dashboard")
    print(f"{'─'*55}")
    output_dir = Path("/sessions/adoring-lucid-rubin/mnt/python-bootcamp")
    export_report(valid_orders, output_dir / "pcb_report.json")

    # 7. Visualization  (Section 11: matplotlib)
    plot_production_dashboard(valid_orders)

    print(f"\n{'═'*55}")
    print("  All steps complete. Happy soldering! 🔧")
    print(f"{'═'*55}\n")
