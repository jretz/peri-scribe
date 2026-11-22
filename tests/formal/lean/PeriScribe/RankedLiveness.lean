import Std

namespace PeriScribe.RankedLiveness

/-- A natural-number rank and weakly fair progress imply arrival at a final state.
    Each nonstuttering step decreases the rank. If no final state is reached,
    progress remains enabled and fairness forces another decrease from every suffix. -/
theorem eventuallyFinal {State : Type}
    (trace : Nat → State) (rank : State → Nat) (final enabled : State → Prop)
    (step : ∀ index, trace (index + 1) = trace index ∨
      rank (trace (index + 1)) < rank (trace index))
    (nonfinalEnables : ∀ state, ¬ final state → enabled state)
    (weakFair : ∀ start, (∀ index, start ≤ index → enabled (trace index)) →
      ∃ index, start ≤ index ∧ trace (index + 1) ≠ trace index) :
    ∃ index, final (trace index) := by
  classical
  refine Classical.byContradiction ?_
  intro absent
  have neverFinal (index : Nat) : ¬ final (trace index) :=
    fun visited => absent ⟨index, visited⟩
  have between {start later : Nat} (afterStart : start ≤ later) :
      rank (trace later) ≤ rank (trace start) := by
    induction afterStart with
    | refl => exact Nat.le_refl _
    | @step index _ previous =>
      rcases step index with equal | smaller
      · simpa only [equal] using previous
      · exact Nat.le_trans (Nat.le_of_lt smaller) previous
  have smallerLater (start : Nat) : ∃ index, rank (trace index) < rank (trace start) := by
    obtain ⟨index, afterStart, moved⟩ := weakFair start
      (fun later _ => nonfinalEnables (trace later) (neverFinal later))
    have lower := (step index).resolve_left moved
    exact ⟨index + 1, Nat.lt_of_lt_of_le lower (between afterStart)⟩
  apply (measure (rank ∘ trace)).wf.induction (C := fun _ => False) 0
  intro index hypothesis
  obtain ⟨later, smaller⟩ := smallerLater index
  exact hypothesis later smaller

/-- An unmoving suffix keeps one individually fair action enabled from its first state. -/
theorem familyFairness {State Action : Type}
    (trace : Nat → State) (enabled : Action → State → Prop)
    (eachFair : ∀ action start, (∀ index, start ≤ index → enabled action (trace index)) →
      ∃ index, start ≤ index ∧ trace (index + 1) ≠ trace index)
    (start : Nat) (available : ∀ index, start ≤ index → ∃ action, enabled action (trace index)) :
    ∃ index, start ≤ index ∧ trace (index + 1) ≠ trace index := by
  classical
  refine Classical.byContradiction ?_
  intro noMove
  simp only [not_exists, not_and, Classical.not_not] at noMove
  have fixed {index : Nat} (afterStart : start ≤ index) :
      trace index = trace start := by
    induction afterStart with
    | refl => rfl
    | @step index afterStart previous => exact (noMove index afterStart).trans previous
  obtain ⟨action, initiallyEnabled⟩ := available start (Nat.le_refl start)
  have staysEnabled index (afterStart : start ≤ index) :
      enabled action (trace index) := by
    simpa only [fixed afterStart] using initiallyEnabled
  obtain ⟨index, afterStart, changed⟩ := eachFair action start staysEnabled
  exact changed (noMove index afterStart)

/-- Individually fair actions suffice when at least one is enabled until completion. -/
theorem eventuallyFinalOfFamily {State Action : Type}
    (trace : Nat → State) (rank : State → Nat) (final : State → Prop)
    (enabled : Action → State → Prop)
    (step : ∀ index, trace (index + 1) = trace index ∨
      rank (trace (index + 1)) < rank (trace index))
    (nonfinalEnables : ∀ state, ¬ final state → ∃ action, enabled action state)
    (eachFair : ∀ action start, (∀ index, start ≤ index → enabled action (trace index)) →
      ∃ index, start ≤ index ∧ trace (index + 1) ≠ trace index) :
    ∃ index, final (trace index) :=
  eventuallyFinal trace rank final (fun state => ∃ action, enabled action state)
    step nonfinalEnables (familyFairness trace enabled eachFair)

end PeriScribe.RankedLiveness
