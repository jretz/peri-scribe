import Std

namespace PeriScribe.SparseEvidence

/-- Observation ranks increase with time. Rank zero is reserved for undated rows. -/
abbrev DiscoveryRow := Nat × Option Int

def discoveryEvidence (rows : List DiscoveryRow) : List (Nat × Int) :=
  rows.filterMap fun row => row.2.map (row.1, ·)

/-- Ties go to the last perimeter, or the last point when only points tie. -/
def latestDiscovery (perimeters points : List DiscoveryRow) : Option (Nat × Int) :=
  (discoveryEvidence (points ++ perimeters)).reverse.maxOn? Prod.fst

theorem discovery_missing_iff (perimeters points : List DiscoveryRow) :
    latestDiscovery perimeters points = none ↔
      ∀ row ∈ points ++ perimeters, row.2 = none := by
  have empty (rows : List (Nat × Int)) : rows.maxOn? Prod.fst = none ↔ rows = [] := by
    cases rows <;> simp [List.maxOn?_cons_eq_some_maxOn]
  rw [latestDiscovery, empty, List.reverse_eq_nil_iff, discoveryEvidence,
    List.filterMap_eq_nil_iff]
  simp only [Option.map_eq_none_iff]

theorem discovery_has_source {perimeters points : List DiscoveryRow}
    (selected : latestDiscovery perimeters points = some (time, value)) :
    (time, some value) ∈ points ++ perimeters := by
  have member := List.maxOn?_mem selected
  rw [List.mem_reverse, discoveryEvidence, List.mem_filterMap] at member
  obtain ⟨⟨observed, discovery⟩, source, agrees⟩ := member
  cases discovery <;> simp at agrees
  obtain ⟨rfl, rfl⟩ := agrees
  exact source

theorem discovery_is_latest {perimeters points : List DiscoveryRow}
    (selected : latestDiscovery perimeters points = some chosen)
    (member : (time, some value) ∈ points ++ perimeters) : time ≤ chosen.1 := by
  have row : (time, value) ∈ (discoveryEvidence (points ++ perimeters)).reverse := by
    rw [List.mem_reverse, discoveryEvidence, List.mem_filterMap]
    exact ⟨_, member, rfl⟩
  have bound := List.le_apply_get_maxOn?_of_mem (f := Prod.fst) row
  unfold latestDiscovery at selected
  simpa [selected] using bound

theorem missing_discovery_preserves_selection (before after : List DiscoveryRow)
    (time : Nat) :
    discoveryEvidence (before ++ [(time, none)] ++ after) =
      discoveryEvidence (before ++ after) := by
  simp [discoveryEvidence]

theorem last_discovery_wins_ties (rows : List DiscoveryRow) (time : Nat)
    (value : Int) (latest : ∀ row ∈ discoveryEvidence rows, row.1 ≤ time) :
    latestDiscovery [(time, some value)] rows = some (time, value) := by
  simp [latestDiscovery, discoveryEvidence, List.maxOn?_cons_eq_some_maxOn]
  apply List.maxOn_eq_head
  simpa [discoveryEvidence] using latest

structure Perimeter where
  measured : Option Int
  supplied : Option Int
  deriving Repr

structure Report where
  size : Option Int
  discovery : Option Int
  final : Option Int
  deriving Repr

/-- Zero remains reporting evidence; only positive geometry is usable mapping. -/
def positive (value : Option Int) : Option Int := value.filter (0 < ·)
def nonnegative (value : Option Int) : Option Int := value.filter (0 ≤ ·)

def lastKnown (values : List (Option Int)) : Option Int := values.findSomeRev? id

def maximum (values : List Int) : Option Int := values.max?

/-- Sparse current size checks only the final reporting row after usable geometry. -/
def latest (dated : List Int) (perimeters : List Perimeter)
    (points : List Report) : Option Int :=
  dated.getLast?.or ((lastKnown (perimeters.map (positive ∘ Perimeter.measured))).or
    ((points.getLast?.bind Report.size).or
      (perimeters.getLast?.bind Perimeter.supplied)))

/-- A measured perimeter masks that row's supplied area, even when supply is larger. -/
def fallback (perimeters : List Perimeter)
    (points incidents : List Report) : List Int :=
  perimeters.filterMap (fun row => (positive row.measured).or
    (nonnegative row.supplied)) ++
    (points ++ incidents).flatMap (fun row =>
      [nonnegative row.size, nonnegative row.discovery, nonnegative row.final]
        |>.filterMap id)

def historical (dated : List Int) (perimeters : List Perimeter)
    (points incidents : List Report) : Option Int :=
  if dated.isEmpty then maximum (fallback perimeters points incidents)
  else maximum dated

def visible (threshold : Int) (area : Option Int) : Bool :=
  area.any (threshold ≤ ·)

theorem maximum_is_evidence (values : List Int) (value : Int)
    (selected : maximum values = some value) : value ∈ values := by
  exact List.max?_mem selected

theorem maximum_bounds_evidence (values : List Int) (value : Int)
    (selected : maximum values = some value) : ∀ item ∈ values, item ≤ value := by
  exact (List.max?_eq_some_iff.mp selected).2

theorem maximum_exists (values : List Int) (item : Int) (member : item ∈ values) :
    ∃ value, maximum values = some value := by
  exact Option.isSome_iff_exists.mp (List.isSome_max?_of_mem member)

/-- Inclusion has an evidence witness rather than a fabricated default zero. -/
theorem visibility_has_witness (values : List Int) (threshold : Int) :
    visible threshold (maximum values) = true ↔
      ∃ value ∈ values, threshold ≤ value := by
  constructor
  · intro accepted
    cases selected : maximum values with
    | none => simp [visible, selected] at accepted
    | some value =>
      exact ⟨value, maximum_is_evidence values value selected,
        by simpa [visible, selected] using accepted⟩
  · rintro ⟨item, member, reaches⟩
    obtain ⟨value, selected⟩ := maximum_exists values item member
    have bound := maximum_bounds_evidence values value selected item member
    simp [visible, selected, Int.le_trans reaches bound]

theorem dated_latest_dominates_sparse (first : Int) (rest : List Int)
    (perimeters : List Perimeter) (points : List Report) :
    latest (first :: rest) perimeters points = (first :: rest).getLast? := by
  exact Option.or_eq_left_of_isSome (by simp)

theorem dated_history_dominates_sparse (first : Int) (rest : List Int)
    (perimeters : List Perimeter) (points incidents : List Report) :
    historical (first :: rest) perimeters points incidents =
      maximum (first :: rest) := by simp [historical]

theorem usable_geometry_precedes_reporting (perimeters : List Perimeter)
    (points : List Report) (area : Int)
    (selected : lastKnown (perimeters.map (positive ∘ Perimeter.measured)) =
      some area) : latest [] perimeters points = some area := by
  simp [latest, selected]

theorem last_point_can_supply_zero (before : List Report) :
    latest [] [] (before ++ [⟨some 0, none, none⟩]) = some 0 := by
  simp [latest, lastKnown]

theorem missing_last_point_does_not_reuse_older_size (before : List Report) :
    latest [] [] (before ++ [⟨none, none, none⟩]) = none := by
  simp [latest, lastKnown]

theorem zero_mapping_cannot_hide_supplied_size (area : Int) (valid : 0 ≤ area) :
    fallback [⟨some 0, some area⟩] [] [] = [area] := by
  simp [fallback, positive, nonnegative, List.filterMap, Option.filter, valid]

theorem sparse_visibility_has_actual_fallback_witness (perimeters : List Perimeter)
    (points incidents : List Report) (threshold : Int) :
    visible threshold (historical [] perimeters points incidents) = true ↔
      ∃ value ∈ fallback perimeters points incidents, threshold ≤ value := by
  simpa [historical] using
    visibility_has_witness (fallback perimeters points incidents) threshold

theorem dated_correction_keeps_historical_qualification (before after : List Int)
    (threshold : Int) (qualified : visible threshold (maximum before) = true) :
    visible threshold (maximum (before ++ after)) = true := by
  obtain ⟨value, member, reaches⟩ :=
    (visibility_has_witness before threshold).mp qualified
  exact (visibility_has_witness (before ++ after) threshold).mpr
    ⟨value, List.mem_append_left _ member, reaches⟩

theorem zero_is_not_missing :
    latest [] [] [⟨some 0, none, none⟩] = some 0 ∧ latest [] [] [] = none := by decide

/-- The first dated estimate deliberately supersedes unrelated undated fallback. -/
theorem first_date_can_remove_sparse_qualification :
    visible 25 (historical [] [⟨some 100, none⟩] [] []) = true ∧
    visible 25 (historical [1] [⟨some 100, none⟩] [] []) = false := by decide

end PeriScribe.SparseEvidence
