import PeriScribe.PerimeterProvenance

namespace PeriScribe.PerimeterVersions

/-- Integer footprints are unit-height rectangles; GEOS is a conformance boundary. -/
structure Observation where
  identity : Nat
  time : Nat
  published : Nat
  serial : Nat
  object : Nat
  feed : Nat
  source : Nat
  category : Nat
  start : Nat
  width : Nat
  capture : Option Nat := none
  captureInEpoch : Bool := true
  flight : Bool := false
  ancestors : List Nat := []
  deriving Repr

def lineage (observation : Observation) : List Nat :=
  observation.identity :: observation.ancestors

/-- A retained source reference represents both the winning and discarded evidence. -/
def inherit (winner loser : Observation) : Observation :=
  { winner with ancestors :=
    (winner.ancestors ++ loser.ancestors ++ [loser.identity]).eraseDups }

theorem inheritance_conserves_all_provenance (winner loser : Observation)
    (source : Nat) :
    source ∈ lineage (inherit winner loser) ↔
      source ∈ lineage winner ∨ source ∈ lineage loser := by
  simp [lineage, inherit, List.mem_eraseDups]
  simp only [or_assoc, or_comm, or_left_comm]

/-- A later publication alone cannot establish a fresh survey. -/
def newCapture (previous current : Observation) : Bool :=
  decide (previous.time < current.time) &&
    ((current.flight && decide (current.object ≠ previous.object)) ||
      match current.capture with
      | none => false
      | some capture => current.captureInEpoch &&
          decide (previous.time < capture ∧ capture ≤ current.time ∧
            current.time ≤ capture + 172800))

theorem publication_alone_is_not_a_survey (previous current : Observation)
    (notFlight : current.flight = false) (noCapture : current.capture = none) :
    newCapture previous current = false := by simp [newCapture, notFlight, noCapture]

theorem fresh_capture_is_later (previous current : Observation)
    (fresh : newCapture previous current = true) : previous.time < current.time := by
  simp only [newCapture, Bool.and_eq_true, decide_eq_true_eq] at fresh
  exact fresh.1

def sameShape (first second : Observation) : Bool :=
  first.start == second.start && first.width == second.width

/-- Keep the current entry's metadata when it inherits an earlier survey. -/
def collapseStepBy (observation : Entry → Observation)
    (setObservation : Entry → Observation → Entry) (retained : List Entry)
    (current : Entry) : List Entry :=
  match retained with
  | [] => [current]
  | previous :: rest =>
    let earlier := observation previous
    let later := observation current
    if sameShape earlier later && !newCapture earlier later then
      setObservation current { inherit later earlier with time := earlier.time } :: rest
    else current :: retained

/-- Reversed output permits constant-time access to the retained preceding version. -/
def collapseStep (retained : List Observation) (current : Observation) :
    List Observation :=
  collapseStepBy id (fun _ updated => updated) retained current

def collapse (observations : List Observation) : List Observation :=
  (observations.foldl collapseStep []).reverse

theorem republication_preserves_effective_time (previous current : Observation)
    (rest : List Observation) (same : sameShape previous current = true)
    (notFresh : newCapture previous current = false) :
    (collapseStep (previous :: rest) current).head?.map Observation.time =
      some previous.time := by simp [collapseStep, collapseStepBy, same, notFresh]

def covered (observations : List Observation) (source : Nat) : Prop :=
  ∃ observation ∈ observations, source ∈ lineage observation

/-- Replacing the observation keeps the sources of both entries in the retained list. -/
theorem collapseStepBy_conserves (observation : Entry → Observation)
    (setObservation : Entry → Observation → Entry)
    (updated : ∀ entry value, observation (setObservation entry value) = value)
    (retained : List Entry) (current : Entry) (source : Nat) :
    (∃ row ∈ collapseStepBy observation setObservation retained current,
      source ∈ lineage (observation row)) ↔
      (∃ row ∈ retained, source ∈ lineage (observation row)) ∨
        source ∈ lineage (observation current) := by
  cases retained with
  | nil => simp [collapseStepBy]
  | cons previous rest =>
    simp only [collapseStepBy]
    split
    · simp only [List.mem_cons, exists_eq_or_imp, updated]
      change (source ∈ lineage (inherit (observation current) (observation previous)) ∨
        _) ↔ _
      rw [inheritance_conserves_all_provenance]
      simp only [or_assoc, or_comm]
    · simp [or_comm]

theorem collapse_step_conserves_provenance (retained : List Observation)
    (current : Observation) (source : Nat) :
    covered (collapseStep retained current) source ↔
      covered retained source ∨ source ∈ lineage current :=
  collapseStepBy_conserves id (fun _ updated => updated) (fun _ _ => rfl) _ _ _

theorem collapse_fold_conserves_provenance (observations retained : List Observation)
    (source : Nat) :
    covered (observations.foldl collapseStep retained) source ↔
      covered retained source ∨ covered observations source := by
  exact PerimeterProvenance.foldl_conserves (covered := (covered · source))
    (fun retained current => collapse_step_conserves_provenance retained current source)
    observations retained

theorem complete_collapse_conserves_provenance (observations : List Observation)
    (source : Nat) :
    covered (collapse observations) source ↔ covered observations source := by
  simp only [collapse, covered, List.mem_reverse]
  change covered (observations.foldl collapseStep []) source ↔
    covered observations source
  rw [collapse_fold_conserves_provenance]
  simp [covered]

/-- Cross multiplication isolates rational overlap thresholds from floating point. -/
def overlap (first second : Observation) (percent : Nat) : Bool :=
  let intersection := min (first.start + first.width) (second.start + second.width) -
    max first.start second.start
  let union := first.width + second.width - intersection
  decide (0 < first.width ∧ 0 < second.width ∧ 0 < union ∧
    percent * union ≤ 100 * intersection)

def revisionPair (first second : Observation) : Bool :=
  decide (first.time ≤ second.time ∧ second.time ≤ first.time + 300) &&
    first.feed == second.feed && decide (0 < first.source) &&
    first.source == second.source &&
    decide (0 < first.category) && first.category == second.category &&
    overlap first second 99

/-- Serial and object identifiers break ties when the selected timestamps agree. -/
def orderKey (timestamp : Observation → Nat) (observation : Observation) : List Nat :=
  [timestamp observation, observation.serial, observation.object]

def laterPublication (first second : Observation) : Bool :=
  decide (orderKey Observation.published first < orderKey Observation.published second)

def revisionWinner (previous current : Observation) : Observation :=
  if laterPublication previous current then inherit current previous
  else inherit previous current

theorem revision_winner_conserves_provenance (previous current : Observation)
    (source : Nat) : source ∈ lineage (revisionWinner previous current) ↔
      source ∈ lineage previous ∨ source ∈ lineage current := by
  unfold revisionWinner
  split <;> rw [inheritance_conserves_all_provenance] <;> simp only [or_comm]

/-- Members are proof witnesses; only anchor and retained evidence affect decisions. -/
structure RevisionGroup where
  anchor : Observation
  retained : Observation
  members : List Observation
  deriving Repr

def bounded (group : RevisionGroup) : Prop :=
  ∀ observation ∈ group.members,
    group.anchor.time ≤ observation.time ∧ observation.time ≤ group.anchor.time + 300

/-- A revision must qualify against both the original anchor and the retained winner. -/
def joinsRevision (anchor retained current : Observation) : Bool :=
  revisionPair anchor current && revisionPair retained current

def revisionStep (groups : List RevisionGroup) (current : Observation) :
    List RevisionGroup :=
  match groups with
  | [] => [⟨current, current, [current]⟩]
  | group :: rest =>
    if joinsRevision group.anchor group.retained current then
      { anchor := group.anchor, retained := revisionWinner group.retained current,
        members := current :: group.members } :: rest
    else ⟨current, current, [current]⟩ :: groups

def revisionGroups (observations : List Observation) : List RevisionGroup :=
  (observations.foldl revisionStep []).reverse

theorem eligible_revision_is_anchor_bounded (first second : Observation)
    (eligible : revisionPair first second = true) :
    first.time ≤ second.time ∧ second.time ≤ first.time + 300 := by
  simp only [revisionPair, Bool.and_eq_true, decide_eq_true_eq, beq_iff_eq] at eligible
  exact eligible.1.1.1.1.1.1

theorem revision_step_keeps_anchor_bound (groups : List RevisionGroup)
    (current : Observation) (valid : ∀ group ∈ groups, bounded group) :
    ∀ group ∈ revisionStep groups current, bounded group := by
  cases groups with
  | nil => simp [revisionStep, bounded]
  | cons previous rest =>
    simp only [revisionStep]
    split
    next accepted =>
      simp only [joinsRevision, Bool.and_eq_true] at accepted
      intro group member
      rcases List.mem_cons.mp member with same | later
      · subst group
        intro observation present
        rcases List.mem_cons.mp present with same | old
        · subst observation
          exact eligible_revision_is_anchor_bounded _ _
            accepted.1
        · exact valid previous (by simp) observation old
      · exact valid group (by simp [later])
    next =>
      intro group member
      rcases List.mem_cons.mp member with same | old
      · subst group
        simp [bounded]
      · exact valid group old

theorem revision_fold_keeps_anchor_bound (observations : List Observation)
    (groups : List RevisionGroup) (valid : ∀ group ∈ groups, bounded group) :
    ∀ group ∈ observations.foldl revisionStep groups, bounded group := by
  exact List.foldlRecOn observations revisionStep valid fun groups bounded current _ =>
    revision_step_keeps_anchor_bound groups current bounded

theorem chained_edits_cannot_extend_revision_window (observations : List Observation) :
    ∀ group ∈ revisionGroups observations, bounded group := by
  intro group member
  exact revision_fold_keeps_anchor_bound observations [] (by simp) group
    (by simpa [revisionGroups] using member)

theorem revision_step_conserves_provenance (groups : List RevisionGroup)
    (current : Observation) (source : Nat) :
    covered ((revisionStep groups current).map RevisionGroup.retained) source ↔
      covered (groups.map RevisionGroup.retained) source ∨
      source ∈ lineage current := by
  cases groups with
  | nil => simp [revisionStep, covered]
  | cons previous rest =>
    simp only [revisionStep]
    split
    · simp only [List.map_cons, covered, List.mem_cons, exists_eq_or_imp]
      rw [revision_winner_conserves_provenance]
      simp only [or_assoc, or_comm]
    · simp [covered, or_comm]

theorem revision_fold_conserves_provenance (observations : List Observation)
    (groups : List RevisionGroup) (source : Nat) :
    covered ((observations.foldl revisionStep groups).map RevisionGroup.retained)
      source ↔
      covered (groups.map RevisionGroup.retained) source ∨
      covered observations source := by
  exact PerimeterProvenance.foldl_conserves
    (covered := fun groups => covered (groups.map RevisionGroup.retained) source)
    (fun groups current => revision_step_conserves_provenance groups current source)
    observations groups

/-- Capture metadata is credible only at or before effective observation time, by at
    most two days. -/
def credible (observation : Observation) : Option Nat :=
  observation.capture.filter (fun captured => observation.captureInEpoch &&
    decide (captured ≤ observation.time ∧ observation.time ≤ captured + 172800))

def superseded (observation preferred : Observation) : Bool :=
  match credible observation with
  | none => false
  | some capture => decide (preferred.time ≤ observation.time ∧
      capture ≤ (credible preferred).getD preferred.time + 14400) &&
      overlap observation preferred 95

def contemporaneous (first second : Observation) : Bool :=
  decide (first.time ≤ second.time + 14400 ∧ second.time ≤ first.time + 14400)

/-- Search preserves input order even when several observations satisfy both tests. -/
def firstIndex {Value : Type} (predicate : Value → Bool) (values : List Value) :
    Option Nat :=
  values.findIdx? predicate

theorem predicate_order_preserves_first_index
    {Value : Type} (geometry time : Value → Bool) (values : List Value) :
    firstIndex (fun value => geometry value && time value) values =
      firstIndex (fun value => time value && geometry value) values := by
  simp only [Bool.and_comm (geometry _) (time _)]

def identicalIndex (values : List Observation) (current : Observation) : Option Nat :=
  firstIndex (fun value => sameShape value current && contemporaneous value current)
    values

def timeFirstIndex (values : List Observation) (current : Observation) : Option Nat :=
  firstIndex (fun value => contemporaneous value current && sameShape value current)
    values

theorem time_first_preserves_identical_observation_index
    (values : List Observation) (current : Observation) :
    timeFirstIndex values current = identicalIndex values current := by
  exact (predicate_order_preserves_first_index
    (fun value => sameShape value current)
    (fun value => contemporaneous value current) values).symm

def canReplace (observation preferred : Observation) : Bool :=
  contemporaneous observation preferred || superseded observation preferred

/-- The first qualified preferred observation retains a losing observation's lineage. -/
def absorb (observation : Observation) : List Observation → Option (List Observation) :=
  PerimeterProvenance.absorbFirst (canReplace observation)
    (fun preferred => inherit preferred observation)

theorem supersession_requires_a_witness (observation : Observation)
    (preferred result : List Observation)
    (replaced : absorb observation preferred = some result) :
    ∃ witness ∈ preferred, canReplace observation witness = true := by
  exact PerimeterProvenance.absorbFirst_has_witness replaced

theorem supersession_conserves_provenance (observation : Observation)
    (preferred result : List Observation)
    (replaced : absorb observation preferred = some result)
    (source : Nat) : covered result source ↔
      covered preferred source ∨ source ∈ lineage observation := by
  exact PerimeterProvenance.absorbFirst_conserves
    (fun preferred => inheritance_conserves_all_provenance preferred observation source)
    replaced

/-- Freshness uses the last actual survey even across many unchanged publications. -/
structure Survey where
  time : Nat
  area : Nat
  shape : Nat
  capture : Option Nat
  inEpoch : Bool
  flight : Bool
  deriving Repr

def hasSurveyEvidence (previous : Option Nat) (current : Survey) : Bool :=
  current.flight || match current.capture with
  | none => false
  | some capture => current.inEpoch && decide (capture ≤ current.time ∧
      current.time ≤ capture + 172800) &&
      (previous.map (fun time => decide (time < capture))).getD true

def surveyed (previous : Option Survey) (current : Survey)
    (difference : Nat → Nat → Nat) : Bool :=
  match previous with
  | none => true
  | some old => hasSurveyEvidence (some old.time) current ||
      decide (1 ≤ difference old.shape current.shape ∧
        old.area ≤ 100 * difference old.shape current.shape)

def surveyStep (previous : Option Survey) (current : Survey)
    (difference : Nat → Nat → Nat) : Option Survey :=
  if surveyed previous current difference then some current else previous

def lastSurvey (observations : List Survey) (previous : Option Survey)
    (difference : Nat → Nat → Nat) : Option Survey :=
  observations.foldl (fun old current => surveyStep old current difference) previous

theorem insignificant_republication_does_not_move_survey (previous current : Survey)
    (difference : Nat → Nat → Nat)
    (notExplicit : hasSurveyEvidence (some previous.time) current = false)
    (insufficient : difference previous.shape current.shape = 0) :
    surveyStep (some previous) current difference = some previous := by
  simp [surveyStep, surveyed, notExplicit, insufficient]

theorem publication_without_evidence_is_not_a_survey (previous : Option Nat)
    (current : Survey) (notFlight : current.flight = false)
    (notCaptured : current.capture = none) :
    hasSurveyEvidence previous current = false := by
  simp [hasSurveyEvidence, notFlight, notCaptured]

theorem capture_evidence_is_not_from_the_future (previous : Option Nat)
    (current : Survey) (notFlight : current.flight = false)
    (evidence : hasSurveyEvidence previous current = true) :
    ∃ capture, current.capture = some capture ∧ capture ≤ current.time := by
  cases captured : current.capture with
  | none => simp [hasSurveyEvidence, notFlight, captured] at evidence
  | some capture =>
    simp only [hasSurveyEvidence, notFlight, Bool.false_or, captured,
      Bool.and_eq_true, decide_eq_true_eq] at evidence
    exact ⟨capture, rfl, evidence.1.2.1⟩

theorem ignored_publications_preserve_last_actual_survey (observations : List Survey)
    (previous : Survey) (difference : Nat → Nat → Nat)
    (unchanged : ∀ current ∈ observations,
      surveyed (some previous) current difference = false) :
    lastSurvey observations (some previous) difference = some previous := by
  apply List.foldlRecOn (motive := fun result => result = some previous)
    observations _ rfl
  intro current same next member
  simp [same, surveyStep, unchanged next member]

end PeriScribe.PerimeterVersions
