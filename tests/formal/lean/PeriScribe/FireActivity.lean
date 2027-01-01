import PeriScribe.List

namespace PeriScribe.FireActivity

/-- Exact acres and signed elapsed seconds abstract unit and clock adapters. -/
structure Observation where
  time : Int
  area : Nat
  deriving Repr, DecidableEq

/-- Source order resolves an equal-time correction in favor of its last sample. -/
def lastSamples : List Observation → List Observation
  | [] => []
  | first :: rest =>
    if rest.any (fun row => row.time == first.time) then lastSamples rest
    else first :: lastSamples rest

/-- Exclude future evidence before selecting equal-time corrections. -/
def visible (reference : Int) (rows : List Observation) : List Observation :=
  lastSamples (rows.filter (fun row => row.time ≤ reference))

/-- The latest eligible observation supplies the starting area of a growth window. -/
def baseline (cutoff : Int) (rows : List Observation) : Option Observation :=
  latestAtOrBefore Observation.time cutoff rows

/-- A peak counts a rebound once and never turns a decrease into growth. -/
def peak (initial : Nat) (rows : List Observation) : Nat :=
  rows.foldl (fun area row => max area row.area) initial

/-- A missing baseline has a separate meaning from measured zero growth. -/
def window (reference width : Int) (rows : List Observation) : Option (Nat × Nat) :=
  let past := visible reference rows
  let cutoff := reference - width
  (baseline cutoff past).map fun selected =>
    (selected.area,
      peak selected.area (past.filter (fun row => cutoff < row.time)) - selected.area)

/-- Cross multiplication preserves strict half-percent boundaries in exact acres. -/
def shortSignal (measurement : Nat × Nat) : Bool :=
  decide (10 < measurement.2 ∧ measurement.1 < 200 * measurement.2)

/-- Either cumulative route requires the independent ten-acre noise floor. -/
def longSignal (measurement : Nat × Nat) : Bool :=
  decide (10 < measurement.2 ∧
    (25 < measurement.2 ∨ measurement.1 < 100 * measurement.2))

def shortWidth : Int := 259200
def longWidth : Int := 604800

/-- Initial grace belongs only to a nonempty stream lacking a short baseline. -/
def streamActive (reference : Int) (rows : List Observation) : Bool :=
  if (visible reference rows).isEmpty then false
  else match window reference shortWidth rows with
    | none => true
    | some measured => shortSignal measured ||
      ((window reference longWidth rows).map longSignal).getD false

inductive Status where
  | inactive
  | active
  | holding
  deriving Repr, DecidableEq

/-- Source inactivity wins; otherwise unknown evidence and either stream can retain Active. -/
def status (sourceActive : Bool) (reference : Int)
    (reported mapped : List Observation) : Status :=
  if !sourceActive then .inactive
  else if (visible reference reported).isEmpty && (visible reference mapped).isEmpty
    then .active
  else if streamActive reference reported || streamActive reference mapped
    then .active
  else .holding

theorem last_samples_single_time (time : Int) (first last : Nat) :
    lastSamples [⟨time, first⟩, ⟨time, last⟩] = [⟨time, last⟩] := by
  simp [lastSamples]

theorem baseline_is_past (cutoff : Int) (rows : List Observation)
    (selected : Observation) (found : baseline cutoff rows = some selected) :
    selected ∈ rows ∧ selected.time ≤ cutoff :=
  latestAtOrBefore_mem found

theorem baseline_none_is_all_future (cutoff : Int) (rows : List Observation)
    (missing : baseline cutoff rows = none) (row : Observation) (member : row ∈ rows) :
    cutoff < row.time := by
  apply Int.lt_of_not_ge
  intro eligible
  have present : row ∈ (rows.filter (fun row => row.time ≤ cutoff)).reverse := by
    simp [member, eligible]
  have found := List.isSome_maxOn?_of_mem (f := Observation.time) present
  unfold baseline latestAtOrBefore at missing
  simp [missing] at found

theorem baseline_is_latest (cutoff : Int) (rows : List Observation)
    (selected candidate : Observation) (found : baseline cutoff rows = some selected)
    (member : candidate ∈ rows) (past : candidate.time ≤ cutoff) :
    candidate.time ≤ selected.time :=
  latestAtOrBefore_maximal found member past

theorem visible_ignores_future (reference : Int) (rows future : List Observation)
    (later : ∀ row ∈ future, reference < row.time) :
    visible reference (rows ++ future) = visible reference rows := by
  have filtered : future.filter (fun row => row.time ≤ reference) = [] := by
    apply List.filter_eq_nil_iff.mpr
    intro row member
    have := later row member
    simp_all
  simp [visible, List.filter_append, filtered]

theorem window_ignores_future (reference width : Int) (rows future : List Observation)
    (later : ∀ row ∈ future, reference < row.time) :
    window reference width (rows ++ future) = window reference width rows := by
  simp only [window, visible_ignores_future reference rows future later]

theorem stream_ignores_future (reference : Int) (rows future : List Observation)
    (later : ∀ row ∈ future, reference < row.time) :
    streamActive reference (rows ++ future) = streamActive reference rows := by
  simp only [streamActive, visible_ignores_future reference rows future later,
    window_ignores_future reference shortWidth rows future later,
    window_ignores_future reference longWidth rows future later]

theorem status_ignores_future (sourceActive : Bool) (reference : Int)
    (reported mapped reportFuture mapFuture : List Observation)
    (reportLater : ∀ row ∈ reportFuture, reference < row.time)
    (mapLater : ∀ row ∈ mapFuture, reference < row.time) :
    status sourceActive reference (reported ++ reportFuture) (mapped ++ mapFuture) =
      status sourceActive reference reported mapped := by
  simp only [status, visible_ignores_future reference reported reportFuture reportLater,
    visible_ignores_future reference mapped mapFuture mapLater,
    stream_ignores_future reference reported reportFuture reportLater,
    stream_ignores_future reference mapped mapFuture mapLater]

theorem inactive_source_has_priority (reference : Int)
    (reported mapped : List Observation) :
    status false reference reported mapped = .inactive := by simp [status]

theorem unknown_stays_active (reference : Int) (reported mapped : List Observation)
    (noReported : visible reference reported = [])
    (noMapped : visible reference mapped = []) :
    status true reference reported mapped = .active := by simp [status, noReported, noMapped]

theorem short_grace_is_active (reference : Int) (rows : List Observation)
    (known : (visible reference rows).isEmpty = false)
    (missing : window reference shortWidth rows = none) :
    streamActive reference rows = true := by simp [streamActive, known, missing]

theorem short_thresholds_are_strict (baseline growth : Nat) :
    shortSignal (baseline, growth) = true ↔ 10 < growth ∧ baseline < 200 * growth := by
  simp [shortSignal]

theorem long_thresholds_are_strict (baseline growth : Nat) :
    longSignal (baseline, growth) = true ↔
      10 < growth ∧ (25 < growth ∨ baseline < 100 * growth) := by
  simp [longSignal]

theorem long_area_route (baseline growth : Nat) (large : 25 < growth) :
    longSignal (baseline, growth) = true := by simp [longSignal]; omega

theorem long_percentage_route (baseline growth : Nat)
    (noise : 10 < growth) (relative : baseline < 100 * growth) :
    longSignal (baseline, growth) = true := by simp [longSignal, noise, relative]

theorem neither_signal_has_no_long_grace (reference : Int) (rows : List Observation)
    (measured : Nat × Nat) (known : (visible reference rows).isEmpty = false)
    (shortKnown : window reference shortWidth rows = some measured)
    (quiet : shortSignal measured = false)
    (longMissing : window reference longWidth rows = none) :
    streamActive reference rows = false := by
  simp [streamActive, known, shortKnown, quiet, longMissing]

theorem no_updates_yields_zero (reference width : Int) (rows : List Observation)
    (selected : Observation) (found : baseline (reference - width)
      (visible reference rows) = some selected)
    (noLater : (visible reference rows).filter
      (fun row => reference - width < row.time) = []) :
    window reference width rows = some (selected.area, 0) := by
  simp [window, found, noLater, peak]

end PeriScribe.FireActivity

namespace PeriScribe.FireActivity

/-- Seconds relative to Pacific midnight. Exclude the first instant of January 8. -/
def crosses (before after : Int) (initial final : Nat) : Bool :=
  decide (-longWidth ≤ before ∧ before < 0 ∧ 0 ≤ after ∧ after < longWidth) &&
    ((decide (after < shortWidth) && shortSignal (initial, final - initial)) ||
      longSignal (initial, final - initial))

theorem crossing_requires_growth (before after : Int) (initial final : Nat)
    (h : crosses before after initial final = true) : initial + 10 < final := by
  simp only [crosses, shortSignal, longSignal, Bool.and_eq_true, Bool.or_eq_true,
    decide_eq_true_eq] at h
  omega

end PeriScribe.FireActivity
