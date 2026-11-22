import Std

namespace PeriScribe.PerimeterProvenance

/-- Updating only the first eligible perimeter preserves the preference order. -/
def absorbFirst (eligible : Entry → Bool) (inherit : Entry → Entry) :
    List Entry → Option (List Entry)
  | [] => none
  | first :: rest =>
    if eligible first then some (inherit first :: rest)
    else (absorbFirst eligible inherit rest).map (first :: ·)

private theorem first_absorption_split {eligible : Entry → Bool}
    {inherit : Entry → Entry}
    {preferred result : List Entry}
    (absorbed : absorbFirst eligible inherit preferred = some result) :
    ∃ before winner after, preferred = before ++ winner :: after ∧
      result = before ++ inherit winner :: after ∧ eligible winner = true := by
  induction preferred generalizing result with
  | nil => simp [absorbFirst] at absorbed
  | cons first rest induction =>
    by_cases qualified : eligible first
    · refine ⟨[], first, rest, rfl, ?_, qualified⟩
      simpa [absorbFirst, qualified] using absorbed.symm
    · obtain ⟨later, found, rfl⟩ := Option.map_eq_some_iff.mp
        (by simpa [absorbFirst, qualified] using absorbed)
      obtain ⟨before, winner, after, rfl, rfl, valid⟩ := induction found
      exact ⟨first :: before, winner, after, rfl, rfl, valid⟩

theorem absorbFirst_has_witness {eligible : Entry → Bool} {inherit : Entry → Entry}
    {preferred result : List Entry}
    (absorbed : absorbFirst eligible inherit preferred = some result) :
    ∃ entry ∈ preferred, eligible entry = true := by
  obtain ⟨_, winner, _, rfl, _, qualified⟩ := first_absorption_split absorbed
  exact ⟨winner, by simp, qualified⟩

/-- The winner represents its original sources and the sources of the absorbed row. -/
theorem absorbFirst_conserves {eligible : Entry → Bool} {inherit : Entry → Entry}
    {represents : Entry → Prop} {added : Prop}
    (conserves : ∀ entry, represents (inherit entry) ↔ represents entry ∨ added)
    {preferred result : List Entry}
    (absorbed : absorbFirst eligible inherit preferred = some result) :
    (∃ entry ∈ result, represents entry) ↔
      (∃ entry ∈ preferred, represents entry) ∨ added := by
  obtain ⟨before, winner, after, rfl, rfl, _⟩ := first_absorption_split absorbed
  simp [or_and_right, exists_or, conserves, or_assoc, or_left_comm, or_comm]

/-- Each step keeps earlier evidence and adds the current row's evidence. -/
theorem foldl_conserves {step : State → Entry → State} {covered : State → Prop}
    {represents : Entry → Prop}
    (conserves : ∀ state entry, covered (step state entry) ↔
      covered state ∨ represents entry) (entries : List Entry) (initial : State) :
    covered (entries.foldl step initial) ↔
      covered initial ∨ ∃ entry ∈ entries, represents entry := by
  induction entries generalizing initial with
  | nil => simp
  | cons first rest induction =>
    rw [List.foldl_cons, induction, conserves]
    simp [or_assoc]

end PeriScribe.PerimeterProvenance
