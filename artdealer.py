# Art Dealer Game 
#
# Run GUI:
#   python artdealer.py
# Headless demo:
#   python artdealer.py --demo
# Run tests:
#   python art_dealer.py --test

import random
import sys
import time
from dataclasses import dataclass, field
from typing import List, Callable, Dict, Optional

# ----------------- Try GUI imports safely -----------------
GUI_AVAILABLE = True
try:
    import tkinter as tk  # type: ignore
    from tkinter import ttk, messagebox  # type: ignore
except Exception:
    GUI_AVAILABLE = False

# ----------------- Optional audio (GUI only; fails gracefully) -----------------
_audio = {}

def play(_name: str) -> None:
    """No-op default; replaced if pygame loads successfully."""
    return

if GUI_AVAILABLE:
    try:
        import pygame  # type: ignore
        pygame.mixer.init()

        def _load_sound(name: str):
            try:
                return pygame.mixer.Sound(name)
            except Exception:
                return None

        _audio["prompt"] = _load_sound("prompt.wav") or _load_sound("prompt.mp3")
        _audio["buy"] = _load_sound("buy.wav") or _load_sound("buy.mp3")
        _audio["win"] = _load_sound("win.wav") or _load_sound("win.mp3")
        _audio["fail"] = _load_sound("fail.wav") or _load_sound("fail.mp3")

        def play(name: str) -> None:
            snd = _audio.get(name)
            if snd:
                snd.play()
    except Exception:
        pass

# ----------------- Card & pattern model -----------------
SUITS = ["♠", "♥", "♦", "♣"]
SUIT_NAMES = {"♠": "spades", "♥": "hearts", "♦": "diamonds", "♣": "clubs"}
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
RANK_VALUES = {"A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13}
FACE_CARDS = {"J", "Q", "K"}
BLACK_SUITS = {"♠", "♣"}
RED_SUITS = {"♥", "♦"}
SINGLE_DIGIT_PRIMES = {2, 3, 5, 7}

@dataclass
class Card:
    suit: str
    rank: str

    @property
    def color(self) -> str:
        return "red" if self.suit in RED_SUITS else "black"

    @property
    def value(self) -> int:
        return RANK_VALUES[self.rank]

    def __str__(self) -> str:
        return f"{self.rank}{self.suit}"

# helper to build a deck
def make_deck() -> List[Card]:
    return [Card(s, r) for s in SUITS for r in RANKS]

# ----------------- Pattern definitions -----------------
BuyFunc = Callable[[List[Card]], List[int]]

@dataclass
class Pattern:
    name: str
    grade_bands: List[str]  # any of: "K-2", "3-5", "6-8"
    description: str
    buy_func: BuyFunc

# Simple helpers

def per_card(pred: Callable[[Card], bool]) -> BuyFunc:
    def f(cards: List[Card]) -> List[int]:
        return [i for i, c in enumerate(cards) if pred(c)]
    return f

def set_all_if(cond: Callable[[List[Card]], bool]) -> BuyFunc:
    def f(cards: List[Card]) -> List[int]:
        return [0, 1, 2, 3] if cond(cards) else []
    return f

def sum_pair(target: int) -> BuyFunc:
    def f(cards: List[Card]) -> List[int]:
        bought = set()
        for i in range(4):
            for j in range(i + 1, 4):
                if cards[i].value + cards[j].value == target:
                    bought.add(i)
                    bought.add(j)
        return sorted(list(bought))
    return f

def ace_and_black_jack() -> BuyFunc:
    def f(cards: List[Card]) -> List[int]:
        idx_ace = [i for i, c in enumerate(cards) if c.rank == "A"]
        idx_bj = [i for i, c in enumerate(cards) if c.rank == "J" and c.suit in BLACK_SUITS]
        if idx_ace and idx_bj:
            return [idx_ace[0], idx_bj[0]]
        return []
    return f

def of_a_kind(min_count: int) -> BuyFunc:
    def f(cards: List[Card]) -> List[int]:
        counts: Dict[str, List[int]] = {}
        for i, c in enumerate(cards):
            counts.setdefault(c.rank, []).append(i)
        bought: List[int] = []
        for idxs in counts.values():
            if len(idxs) >= min_count:
                bought.extend(idxs)
        return sorted(set(bought))
    return f

# Flush-like: all same suit => buy all 4, else none
same_suit_all = set_all_if(lambda cs: len({c.suit for c in cs}) == 1)

# Straight-like (4 in sequence values)

def is_straight4(cards: List[Card]) -> bool:
    vals = sorted({c.value for c in cards})
    if len(vals) != 4:
        return False
    return vals == list(range(vals[0], vals[0] + 4))

straight_all = set_all_if(is_straight4)

PATTERNS: List[Pattern] = [
    # K-2
    Pattern("All Red", ["K-2", "3-5", "6-8"], "Dealer buys only red cards.", per_card(lambda c: c.color == "red")),
    Pattern("All Black", ["K-2", "3-5", "6-8"], "Dealer buys only black cards.", per_card(lambda c: c.color == "black")),
    Pattern("All Hearts", ["K-2", "3-5", "6-8"], "Dealer buys only hearts.", per_card(lambda c: c.suit == "♥")),
    Pattern("All Queens", ["K-2", "3-5", "6-8"], "Dealer buys any Queens.", per_card(lambda c: c.rank == "Q")),
    # 3-5
    Pattern("Single-Digit Primes", ["3-5", "6-8"], "Dealer buys cards with prime values 2,3,5,7.", per_card(lambda c: c.value in SINGLE_DIGIT_PRIMES)),
    Pattern("Sum to 9 (Pairs)", ["3-5", "6-8"], "Dealer buys any cards that form pairs summing to 9.", sum_pair(9)),
    Pattern("Ace and a Black Jack", ["3-5", "6-8"], "Dealer buys an Ace and a black Jack if both appear.", ace_and_black_jack()),
    # 6-8
    Pattern("Same Suit (Flush-4)", ["6-8"], "Dealer buys all 4 if all suits match.", same_suit_all),
    Pattern("Pair/Trips (Same Rank)", ["6-8"], "Dealer buys cards that are part of a pair or triple.", of_a_kind(2)),
    Pattern("Straight of 4", ["6-8"], "Dealer buys all 4 if their values form a 4-length straight.", straight_all),
]

GRADE_BANDS = ["K-2", "3-5", "6-8"]

# ----------------- Game state -----------------
@dataclass
class TurnRecord:
    cards: List[Card]
    bought_indices: List[int]
    timestamp: float

@dataclass
class Session:
    grade: str
    two_player: bool
    hidden_rule: Pattern
    turns: List[TurnRecord] = field(default_factory=list)
    guesses_made: int = 0
    won: bool = False
    # Cumulative evidence: cards the dealer bought and the student decided to keep
    kept_cards: List[Card] = field(default_factory=list)  # up to 4

# --------- Shared helpers ---------

def quartet_complete(rule: Pattern, quartet: List[Card]) -> bool:
    """Decide if the Kept quartet is sufficient evidence to allow a guess.
    Default: complete if the rule would buy all 4 from this quartet.
    Special-cases for rules that never buy 4 at once (e.g., Ace+BlackJack).
    """
    if len(quartet) != 4:
        return False
    bought = rule.buy_func(quartet)
    if sorted(bought) == [0, 1, 2, 3]:
        return True
    if rule.name == "Ace and a Black Jack":
        has_ace = any(c.rank == "A" for c in quartet)
        has_black_j = any((c.rank == "J" and c.suit in BLACK_SUITS) for c in quartet)
        return has_ace and has_black_j
    if rule.name == "Pair/Trips (Same Rank)":
        ranks = {}
        for c in quartet:
            ranks[c.rank] = ranks.get(c.rank, 0) + 1
        return any(v >= 2 for v in ranks.values())
    return False
    bought = rule.buy_func(quartet)
    return sorted(bought) == [0,1,2,3]

# ----------------- GUI Implementation (only if available) -----------------
if GUI_AVAILABLE:

    class ArtDealerGame(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title("Art Dealer Game (K-8)")
            self.geometry("1080x760")
            self.configure(bg="#0f172a")

            self.session: Optional[Session] = None
            self.visible_pool: List[Card] = []

            self._build_ui()
            self._show_start_dialog()

        def _build_ui(self):
            top = tk.Frame(self, bg="#0f172a"); top.pack(fill=tk.X, pady=10)
            self.lbl_mode = tk.Label(top, text="Mode:", fg="white", bg="#0f172a", font=("Segoe UI", 12, "bold")); self.lbl_mode.pack(side=tk.LEFT, padx=(20,8))
            self.lbl_rule_obscured = tk.Label(top, text="Hidden Rule: ???", fg="#a3e635", bg="#0f172a", font=("Segoe UI", 12)); self.lbl_rule_obscured.pack(side=tk.LEFT)
            self.btn_new = ttk.Button(top, text="New Game", command=self._show_start_dialog); self.btn_new.pack(side=tk.RIGHT, padx=10)

            info = tk.Frame(self, bg="#0f172a"); info.pack(fill=tk.X)
            self.lbl_turns = tk.Label(info, text="Turns: 0", fg="#e2e8f0", bg="#0f172a", font=("Segoe UI", 11)); self.lbl_turns.pack(side=tk.LEFT, padx=20)
            self.lbl_guesses = tk.Label(info, text="Guesses: 0/3", fg="#e2e8f0", bg="#0f172a", font=("Segoe UI", 11)); self.lbl_guesses.pack(side=tk.LEFT, padx=20)
            self.lbl_status = tk.Label(info, text="Place cards for empty Kept slots, press SELL", fg="#93c5fd", bg="#0f172a", font=("Segoe UI", 11, "italic")); self.lbl_status.pack(side=tk.LEFT, padx=20)

            main = tk.Frame(self, bg="#0f172a"); main.pack(fill=tk.BOTH, expand=True, padx=16, pady=8)
            left = tk.Frame(main, bg="#111827", bd=0, highlightthickness=0); left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0,8))
            right = tk.Frame(main, bg="#111827", bd=0, highlightthickness=0, width=320); right.pack(side=tk.RIGHT, fill=tk.Y)

            # Kept Quartet panel
            kept_wrap = tk.Frame(left, bg="#111827"); kept_wrap.pack(fill=tk.X, pady=(8,6))
            tk.Label(kept_wrap, text="Kept Quartet (goal: fill all 4 with cards the dealer buys)", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=12)
            self.kept_frame = tk.Frame(kept_wrap, bg="#111827"); self.kept_frame.pack(fill=tk.X, padx=12, pady=6)
            self.kept_labels: List[tk.Label] = []
            for _ in range(4):
                lab = tk.Label(self.kept_frame, text="[empty]", width=10, height=2, bg="#0b1220", fg="#cbd5e1", font=("Consolas", 14, "bold"), bd=1, relief="ridge")
                lab.pack(side=tk.LEFT, padx=6)
                self.kept_labels.append(lab)
            tools = tk.Frame(kept_wrap, bg="#111827"); tools.pack(fill=tk.X, padx=12)
            ttk.Button(tools, text="Remove Last", command=self._kept_pop).pack(side=tk.LEFT, padx=4)
            ttk.Button(tools, text="Reset Kept", command=self._kept_reset).pack(side=tk.LEFT, padx=4)

            # Pool + selection
            pool_wrap = tk.Frame(left, bg="#111827"); pool_wrap.pack(fill=tk.BOTH, expand=True, pady=6)
            tk.Label(pool_wrap, text="Choose cards to SELL (up to remaining empty Kept slots)", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=12, pady=(8,0))
            self.pool_frame = tk.Frame(pool_wrap, bg="#111827"); self.pool_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

            sel = tk.Frame(left, bg="#111827"); sel.pack(fill=tk.X, pady=6)
            self.selection_labels: List[tk.Label] = []
            for _ in range(4):
                lab = tk.Label(sel, text="-", width=8, height=2, bg="#1f2937", fg="#e5e7eb", font=("Consolas", 16, "bold"), bd=1, relief="ridge")
                lab.pack(side=tk.LEFT, padx=6, pady=4)
                self.selection_labels.append(lab)

            actions = tk.Frame(left, bg="#111827"); actions.pack(fill=tk.X, pady=6)
            self.btn_sell = ttk.Button(actions, text="SELL →", command=self._sell); self.btn_sell.pack(side=tk.LEFT, padx=6)
            self.btn_guess = ttk.Button(actions, text="Guess Rule", command=self._guess_rule); self.btn_guess.pack(side=tk.LEFT, padx=6)
            self.btn_hint = ttk.Button(actions, text="Hint", command=self._hint); self.btn_hint.pack(side=tk.LEFT, padx=6)
            self.btn_refresh = ttk.Button(actions, text="Refresh Cards", command=self._refresh_pool); self.btn_refresh.pack(side=tk.LEFT, padx=6)

            self.bought_frame = tk.Frame(left, bg="#111827"); self.bought_frame.pack(fill=tk.BOTH, expand=True, pady=6)

            tk.Label(right, text="Trends", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=12, pady=(8,0))
            self.canvas_trends = tk.Canvas(right, bg="#0b1220", width=260, height=360, highlightthickness=0); self.canvas_trends.pack(padx=10, pady=10)
            self.btn_trends = ttk.Button(right, text="Update Trends", command=self._draw_trends); self.btn_trends.pack(pady=(0,12))

            foot = tk.Frame(self, bg="#0f172a"); foot.pack(fill=tk.X, pady=6)
            self.lbl_footer = tk.Label(foot, text="Goal: Get all 4 bought in a turn, then correctly name the rule (max 3 guesses).", fg="#a7f3d0", bg="#0f172a", font=("Segoe UI", 10)); self.lbl_footer.pack(pady=4)

            style = ttk.Style()
            try:
                style.theme_use('clam')
            except Exception:
                pass
            style.configure('TButton', padding=6)

            self.selected_indices: List[int] = []

        def _show_start_dialog(self):
            dlg = tk.Toplevel(self); dlg.title("Start New Game"); dlg.grab_set(); dlg.transient(self); dlg.configure(bg="#111827")
            tk.Label(dlg, text="Choose Grade Band", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(padx=16, pady=(16,8))
            grade_var = tk.StringVar(value="K-2")
            for g in GRADE_BANDS:
                ttk.Radiobutton(dlg, text=g, variable=grade_var, value=g).pack(anchor="w", padx=20)

            tk.Label(dlg, text="Mode", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(padx=16, pady=(12,8))
            mode_var = tk.StringVar(value="Solo")
            ttk.Radiobutton(dlg, text="Solo (Computer is Dealer)", variable=mode_var, value="Solo").pack(anchor="w", padx=20)
            ttk.Radiobutton(dlg, text="2-Player (Student as Dealer)", variable=mode_var, value="Two").pack(anchor="w", padx=20)

            rule_frame = tk.Frame(dlg, bg="#111827"); rule_frame.pack(fill=tk.X, padx=16, pady=10)
            tk.Label(rule_frame, text="If 2-Player: Dealer picks a rule", bg="#111827", fg="#94a3b8").pack(anchor="w")
            rule_combo = ttk.Combobox(rule_frame, state="readonly"); rule_combo.pack(fill=tk.X)

            def on_grade_change(*_):
                rules = [p.name for p in PATTERNS if grade_var.get() in p.grade_bands]
                rule_combo["values"] = rules
                if rules:
                    rule_combo.current(0)
            grade_var.trace_add('write', on_grade_change); on_grade_change()

            btns = tk.Frame(dlg, bg="#111827"); btns.pack(fill=tk.X, pady=16)

            def start():
                grade = grade_var.get(); two = (mode_var.get() == "Two")
                if two and not rule_combo.get():
                    messagebox.showinfo("Pick a Rule", "In 2-Player mode, the dealer must pick a rule.")
                    return
                hidden = next(p for p in PATTERNS if p.name == rule_combo.get()) if two else random.choice([p for p in PATTERNS if grade in p.grade_bands])
                self._start_session(grade, two, hidden); dlg.destroy()
            ttk.Button(btns, text="Start", command=start).pack(side=tk.RIGHT, padx=10)
            ttk.Button(btns, text="Cancel", command=dlg.destroy).pack(side=tk.RIGHT)

        def _start_session(self, grade: str, two_player: bool, hidden_rule: Pattern):
            self.session = Session(grade=grade, two_player=two_player, hidden_rule=hidden_rule)
            self.lbl_mode.config(text=f"Mode: {grade} | {'2-Player' if two_player else 'Solo'}")
            self.lbl_rule_obscured.config(text="Hidden Rule: ???" if not two_player else f"Hidden Rule (2P): {hidden_rule.name}")
            self.lbl_turns.config(text="Turns: 0"); self.lbl_guesses.config(text="Guesses: 0/3")
            self.lbl_status.config(text="Place cards for empty Kept slots, press SELL")
            self._refresh_pool(); self._clear_selection(); self._clear_bought(); self._render_kept(); self._draw_trends(); play("prompt")

        def _refresh_pool(self):
            deck = make_deck(); random.shuffle(deck)
            self.visible_pool = deck[:12]
            self._render_pool(); self._clear_selection()

        def _render_pool(self):
            for w in self.pool_frame.winfo_children(): w.destroy()
            self.pool_buttons = []
            for i, card in enumerate(self.visible_pool):
                btn = tk.Button(self.pool_frame, text=str(card), width=6, height=2,
                                bg="#1f2937", fg=("#fca5a5" if card.color == "red" else "#e5e7eb"),
                                font=("Consolas", 16, "bold"), bd=1, relief="ridge",
                                command=lambda idx=i: self._toggle_select(idx))
                r, c = divmod(i, 4); btn.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
                self.pool_buttons.append(btn)
            for r in range(3): self.pool_frame.grid_rowconfigure(r, weight=1)
            for c in range(4): self.pool_frame.grid_columnconfigure(c, weight=1)
            self._update_selection_limit()

        def _toggle_select(self, idx: int):
            max_sel = self._remaining_kept_slots()
            if idx in self.selected_indices:
                self.selected_indices.remove(idx)
            else:
                if len(self.selected_indices) >= max_sel:
                    messagebox.showinfo("Limit", f"You can select up to {max_sel} card(s) for the empty Kept slots.")
                    return
                self.selected_indices.append(idx)
            self._render_selection()

        def _render_selection(self):
            cards = [self.visible_pool[i] for i in self.selected_indices]
            for i in range(4):
                if i < len(cards):
                    c = cards[i]
                    self.selection_labels[i].config(text=str(c), bg="#0b3d2e" if c.color == "black" else "#3b1d1d",
                                                    fg=("#fca5a5" if c.color == "red" else "#e5e7eb"))
                else:
                    self.selection_labels[i].config(text="-", bg="#1f2937", fg="#e5e7eb")

        def _clear_selection(self):
            self.selected_indices.clear(); self._render_selection(); self._update_selection_limit()

        def _sell(self):
            if not self.session: return
            max_sel = self._remaining_kept_slots()
            if len(self.selected_indices) == 0:
                messagebox.showinfo("Pick Cards", "Select cards to SELL for the empty Kept slots."); return
            if len(self.selected_indices) > max_sel:
                messagebox.showinfo("Limit", f"Select at most {max_sel} card(s) this turn."); return
            cards = [self.visible_pool[i] for i in self.selected_indices]
            bought_idxs = self.session.hidden_rule.buy_func(cards)

            # record turn
            self.session.turns.append(TurnRecord(cards=cards, bought_indices=bought_idxs, timestamp=time.time()))
            self.lbl_turns.config(text=f"Turns: {len(self.session.turns)}")

            # Move bought cards into Kept (up to 4), dedup by string repr
            kept_set = {str(c) for c in self.session.kept_cards}
            for i in bought_idxs:
                if len(self.session.kept_cards) >= 4:
                    break
                card = cards[i]
                if str(card) not in kept_set:
                    self.session.kept_cards.append(card)
                    kept_set.add(str(card))

            play("buy"); self.lbl_status.config(text=f"Dealer bought {len(bought_idxs)}/{len(cards)}; Kept: {len(self.session.kept_cards)}/4")
            self._render_bought(cards, bought_idxs)
            self._render_kept()
            self._clear_selection()

            # Check completion
            if len(self.session.kept_cards) == 4 and quartet_complete(self.session.hidden_rule, self.session.kept_cards):
                self.lbl_status.config(text="Kept Quartet complete! You may Guess the Rule now.")


        def _render_bought(self, cards: List[Card], bought_idxs: List[int]):
            for w in self.bought_frame.winfo_children(): w.destroy()
            tk.Label(self.bought_frame, text="Bought Result", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=12, pady=(4,2))
            grid = tk.Frame(self.bought_frame, bg="#111827"); grid.pack(padx=12, pady=6)
            for i, c in enumerate(cards):
                color_bg = "#064e3b" if i in bought_idxs else "#4b5563"
                fg = "#fca5a5" if c.color == "red" else "#e5e7eb"
                tk.Label(grid, text=str(c), width=8, height=2, bg=color_bg, fg=fg, font=("Consolas", 16, "bold")).grid(row=0, column=i, padx=6, pady=6)

        def _clear_bought(self):
            for w in self.bought_frame.winfo_children(): w.destroy()

        def _guess_rule(self):
            if not self.session: return
            if self.session.guesses_made >= 3:
                messagebox.showinfo("No more guesses", "You've used all 3 guesses. Start a new game."); return
            any_all4 = any(len(t.bought_indices) == 4 for t in self.session.turns)
            kept_ready = len(self.session.kept_cards) == 4 and quartet_complete(self.session.hidden_rule, self.session.kept_cards)
            if not (any_all4 or kept_ready):
                messagebox.showinfo("Not yet", "Get either a single turn with 4/4 bought OR complete the Kept Quartet."); return

            options = [p.name for p in PATTERNS if self.session.grade in p.grade_bands]
            dlg = tk.Toplevel(self); dlg.title("Guess the Rule"); dlg.transient(self); dlg.grab_set(); dlg.configure(bg="#111827")
            tk.Label(dlg, text="Pick the dealer's rule:", bg="#111827", fg="#f1f5f9", font=("Segoe UI", 12, "bold")).pack(padx=16, pady=(16,6))
            cb = ttk.Combobox(dlg, state="readonly", values=options); cb.pack(fill=tk.X, padx=16); cb.current(0)

            def submit():
                self.session.guesses_made += 1
                self.lbl_guesses.config(text=f"Guesses: {self.session.guesses_made}/3")
                if cb.get() == self.session.hidden_rule.name:
                    self.session.won = True; self._celebrate(); play("win")
                    self.lbl_status.config(text=f"Correct! Rule was: {self.session.hidden_rule.name}")
                    self.lbl_rule_obscured.config(text=f"Rule: {self.session.hidden_rule.name}")
                    self._show_summary(); dlg.destroy()
                else:
                    play("fail"); remain = 3 - self.session.guesses_made
                    if remain <= 0:
                        self.lbl_status.config(text=f"Out of guesses. Rule was: {self.session.hidden_rule.name}")
                        self.lbl_rule_obscured.config(text=f"Rule: {self.session.hidden_rule.name}")
                        self._show_summary(); dlg.destroy()
                    else:
                        messagebox.showinfo("Try again", f"Not quite. You have {remain} guess(es) left.")
            ttk.Button(dlg, text="Submit", command=submit).pack(pady=12)

        def _hint(self):
            if not self.session: return
            r = self.session.hidden_rule
            if "Red" in r.name or "Black" in r.name: msg = "Color might be the clue."
            elif "Hearts" in r.name: msg = "Suits may matter."
            elif "Queens" in r.name: msg = "Face cards could be key."
            elif "Primes" in r.name: msg = "Try values 2,3,5,7."
            elif "Sum to" in r.name: msg = "Look for two cards adding to a target."
            elif "Black Jack" in r.name: msg = "An Ace with a black Jack together might trigger."
            elif "Same Suit" in r.name: msg = "Try matching suits."
            elif "Pair/Trips" in r.name: msg = "Same-number cards go together."
            elif "Straight" in r.name: msg = "Consecutive numbers help."
            else: msg = "Try changing suit, color or numbers together."
            play("prompt"); messagebox.showinfo("Hint", msg)

        # ---- Kept helpers ----
        def _render_kept(self):
            for i in range(4):
                if self.session and i < len(self.session.kept_cards):
                    c = self.session.kept_cards[i]
                    self.kept_labels[i].config(text=str(c), bg="#0b3d2e" if c.color == "black" else "#3b1d1d",
                                               fg=("#fca5a5" if c.color == "red" else "#e5e7eb"))
                else:
                    self.kept_labels[i].config(text="[empty]", bg="#0b1220", fg="#cbd5e1")

        def _kept_pop(self):
            if self.session and self.session.kept_cards:
                self.session.kept_cards.pop()
                self._render_kept(); self._update_selection_limit()

        def _kept_reset(self):
            if self.session:
                self.session.kept_cards.clear()
                self._render_kept(); self._update_selection_limit()

        def _remaining_kept_slots(self) -> int:
            return 4 - (len(self.session.kept_cards) if self.session else 0)

        def _update_selection_limit(self):
            # Visual hint in footer
            rem = self._remaining_kept_slots()
            self.lbl_footer.config(text=f"Goal: Fill Kept Quartet (remaining slots: {rem}), or get 4/4 in one turn, then Guess.")

        def _celebrate(self):
            canv = self.canvas_trends; w = int(canv["width"]); h = int(canv["height"])
            parts = []
            for _ in range(25):
                x = random.randint(10, w - 10); y = h + random.randint(0, 60); r = random.randint(6, 12)
                parts.append(canv.create_oval(x - r, y - r, x + r, y + r, fill="#86efac", outline=""))
            def step():
                done = True
                for pid in parts:
                    canv.move(pid, 0, -6)
                    _, y1, _, y2 = canv.coords(pid)
                    if y2 > -10: done = False
                if not done: canv.after(40, step)
                else:
                    for pid in parts: canv.delete(pid)
            step()

        def _show_summary(self):
            if not self.session: return
            s = self.session
            total_turns = len(s.turns)
            all4 = sum(1 for t in s.turns if len(t.bought_indices) == 4)
            msg = (f"Result: {'WIN' if s.won else 'LOSE'}\n\n"
                   f"Rule: {s.hidden_rule.name}\n"
                   f"Turns taken: {total_turns}\n"
                   f"Turns with all 4 bought: {all4}\n"
                   f"Guesses used: {s.guesses_made}/3\n")
            messagebox.showinfo("Attempt Summary", msg)

        def _draw_trends(self):
            canv = self.canvas_trends; canv.delete("all")
            last = self.session.turns[-10:] if self.session and self.session.turns else []
            counts = {"♠": 0, "♥": 0, "♦": 0, "♣": 0}
            for t in last:
                for i in t.bought_indices:
                    counts[t.cards[i].suit] += 1
            w = int(canv["width"]); h = int(canv["height"]); pad = 24
            canv.create_rectangle(0, 0, w, h, fill="#0b1220", outline="")
            canv.create_line(pad, h - pad, w - pad, h - pad, fill="#64748b")
            canv.create_line(pad, pad, pad, h - pad, fill="#64748b")
            suits = ["♠", "♥", "♦", "♣"]; maxv = max(counts.values()) if counts else 1
            bw = (w - 2 * pad) / 4 * 0.6
            for idx, s in enumerate(suits):
                x = pad + (idx + 0.5) * (w - 2 * pad) / 4
                val = counts[s]
                bh = 0 if maxv == 0 else (h - 2 * pad) * (val / maxv)
                canv.create_rectangle(x - bw / 2, h - pad - bh, x + bw / 2, h - pad, fill="#93c5fd", outline="")
                canv.create_text(x, h - pad + 12, text=SUIT_NAMES[s], fill="#cbd5e1", font=("Segoe UI", 9))
                canv.create_text(x, h - pad - bh - 10, text=str(val), fill="#cbd5e1", font=("Segoe UI", 10))

# ----------------- Headless CLI demo -----------------

def simulate_turn(hidden_rule: Pattern, cards: List[Card]) -> List[int]:
    """Return indices bought for the given 4 cards under hidden_rule."""
    return hidden_rule.buy_func(cards)


def _supports_unicode() -> bool:
    enc = getattr(sys.stdout, "encoding", None) or ""
    return "UTF" in enc.upper()

_SU_MAP = {"♠": "S", "♥": "H", "♦": "D", "♣": "C"}

def _fmt_card(c: Card) -> str:
    if _supports_unicode():
        return str(c)
    suit = _SU_MAP.get(c.suit, c.suit)
    return f"{c.rank}{suit}"


def demo_run(grade: str = "K-2", turns: int = 3, seed: Optional[int] = 42) -> None:
    """Headless demo with cumulative kept logic simulation (text-only)."""
    if seed is not None:
        random.seed(seed)
    allowed = [p for p in PATTERNS if grade in p.grade_bands]
    hidden = random.choice(allowed)
    kept: List[Card] = []
    print(f"[DEMO] Grade: {grade} | Hidden Rule: ??? | Cumulative Kept enabled")
    for t in range(1, turns + 1):
        deck = make_deck(); random.shuffle(deck)
        remaining = 4 - len(kept)
        hand = deck[:remaining]
        bought = simulate_turn(hidden, hand)
        for i in bought:
            if len(kept) < 4:
                kept.append(hand[i])
        cards_s = " ".join(_fmt_card(c) for c in hand)
        print(f"Turn {t}: SELL {cards_s} -> Dealer bought {len(bought)}/{len(hand)}; Kept {len(kept)}/4")
        if len(kept) == 4 and quartet_complete(hidden, kept):
            print("[DEMO] Kept Quartet complete; you may Guess now.")
            break
    print(f"[REVEAL] Hidden Rule was: {hidden.name}")

# ----------------- Tests -----------------

def _mk(*codes: str) -> List[Card]:
    """Helper: build 4 cards from codes like 'A♠', '10♥', 'J♣'."""
    out: List[Card] = []
    for code in codes:
        # rank may be 10
        if code.startswith("10"):
            rank = "10"; suit = code[2:]
        else:
            rank = code[:-1]; suit = code[-1]
        out.append(Card(suit, rank))
    assert len(out) == 4, "Tests expect 4 cards"
    return out


def run_tests() -> None:
    # Existing pattern tests (unchanged semantics)
    patt = next(p for p in PATTERNS if p.name == "All Red")
    bought = simulate_turn(patt, _mk("A♥", "2♦", "K♥", "9♦"))
    assert bought == [0,1,2,3]

    patt = next(p for p in PATTERNS if p.name == "All Black")
    bought = simulate_turn(patt, _mk("A♠", "2♣", "K♣", "9♦"))
    assert bought == [0,1,2]

    patt = next(p for p in PATTERNS if p.name == "All Hearts")
    bought = simulate_turn(patt, _mk("A♥", "2♥", "K♣", "9♥"))
    assert bought == [0,1,3]

    patt = next(p for p in PATTERNS if p.name == "All Queens")
    bought = simulate_turn(patt, _mk("Q♣", "2♥", "Q♦", "9♥"))
    assert bought == [0,2]

    patt = next(p for p in PATTERNS if p.name == "Single-Digit Primes")
    bought = simulate_turn(patt, _mk("2♣", "3♥", "K♦", "7♥"))
    assert bought == [0,1,3]

    patt = next(p for p in PATTERNS if p.name == "Sum to 9 (Pairs)")
    bought = simulate_turn(patt, _mk("2♣", "7♥", "5♦", "4♥"))
    assert bought == [0,1,2,3]

    patt = next(p for p in PATTERNS if p.name == "Ace and a Black Jack")
    bought = simulate_turn(patt, _mk("A♣", "J♠", "5♦", "4♥"))
    assert bought == [0,1]
    bought = simulate_turn(patt, _mk("A♣", "J♥", "5♦", "4♥"))
    assert bought == []

    patt = next(p for p in PATTERNS if p.name == "Same Suit (Flush-4)")
    bought = simulate_turn(patt, _mk("2♣", "7♣", "5♣", "4♣"))
    assert bought == [0,1,2,3]
    bought = simulate_turn(patt, _mk("2♣", "7♣", "5♣", "4♥"))
    assert bought == []

    patt = next(p for p in PATTERNS if p.name == "Pair/Trips (Same Rank)")
    bought = simulate_turn(patt, _mk("2♣", "2♥", "5♣", "5♥"))
    assert bought == [0,1,2,3]
    bought = simulate_turn(patt, _mk("K♣", "K♥", "K♦", "5♥"))
    assert bought == [0,1,2]

    patt = next(p for p in PATTERNS if p.name == "Straight of 4")
    bought = simulate_turn(patt, _mk("3♣", "4♥", "5♦", "6♥"))
    assert bought == [0,1,2,3]
    bought = simulate_turn(patt, _mk("3♣", "4♥", "5♦", "7♥"))
    assert bought == []

    # New tests: quartet completion logic
    assert quartet_complete(next(p for p in PATTERNS if p.name == "All Red"), _mk("A♥", "3♦", "5♥", "9♦"))
    assert not quartet_complete(next(p for p in PATTERNS if p.name == "All Red"), _mk("A♥", "3♦", "5♥", "9♣"))

    assert quartet_complete(next(p for p in PATTERNS if p.name == "Sum to 9 (Pairs)"), _mk("2♣", "7♦", "4♥", "5♣"))
    assert not quartet_complete(next(p for p in PATTERNS if p.name == "Sum to 9 (Pairs)"), _mk("2♣", "7♦", "4♥", "6♣"))

    assert quartet_complete(next(p for p in PATTERNS if p.name == "Ace and a Black Jack"), _mk("A♣", "J♣", "A♦", "J♠"))
    assert not quartet_complete(next(p for p in PATTERNS if p.name == "Ace and a Black Jack"), _mk("A♣", "J♥", "A♦", "Q♠"))

    assert quartet_complete(next(p for p in PATTERNS if p.name == "Pair/Trips (Same Rank)"), _mk("9♣", "9♦", "3♥", "4♠"))
    assert not quartet_complete(next(p for p in PATTERNS if p.name == "Pair/Trips (Same Rank)"), _mk("9♣", "8♦", "3♥", "4♠"))

    print("ALL TESTS PASSED")

# ----------------- Program entry -----------------

def main(argv: List[str]) -> int:
    # Command flags
    if "--test" in argv:
        run_tests()
        return 0
    if "--demo" in argv or not GUI_AVAILABLE:
        # If GUI missing, auto-fallback to headless demo
        grade = "K-2"
        for i, g in enumerate(GRADE_BANDS, 1):
            if f"--{g}" in argv:
                grade = g
                break
        demo_run(grade=grade)
        if not GUI_AVAILABLE:
            print("\n[INFO] Tkinter not available; ran headless demo instead of GUI.")
        return 0

    # Try to start GUI; if display fails, fallback
    try:
        print("[INFO] Launching GUI… (if no window appears, run with --demo)")
        app = ArtDealerGame()  # type: ignore[name-defined]
        app.mainloop()
        return 0
    except Exception as e:
        print(f"[WARN] GUI failed to start: {e}\nFalling back to headless demo…")
        demo_run()
        return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
