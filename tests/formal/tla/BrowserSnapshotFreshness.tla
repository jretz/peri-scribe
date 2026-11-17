---------------------- MODULE BrowserSnapshotFreshness ----------------------
EXTENDS Naturals, Integers, Sequences, FiniteSets

CONSTANT MaximumSteps
Minute == 60000
Limit == 390 * Minute
ClockEvents == {"start", "boundary", "beyond", "later"}
AcceptedEvents == {"origin", "current", "future"}
IgnoredEvents == {"not modified", "http error", "invalid", "reject"}
Events == ClockEvents \cup AcceptedEvents \cup IgnoredEvents
ClockValue(event) == CASE event = "start" -> 0
                         [] event = "boundary" -> Limit
                         [] event = "beyond" -> Limit + 1
                         [] OTHER -> 402 * Minute
GenerationValue(event, observed) == CASE event = "origin" -> 0
                                       [] event = "current" -> observed
                                       [] OTHER -> observed + 1
ElapsedMinutes(observed, generation) ==
    IF observed < generation THEN 0 ELSE (observed - generation) \div Minute

VARIABLES clock, loaded, generatedAt, alert, ageMinutes, trace
variables == <<clock, loaded, generatedAt, alert, ageMinutes, trace>>

Init == /\ clock = 0 /\ loaded = FALSE /\ generatedAt = 0
        /\ alert = FALSE /\ ageMinutes = 0 /\ trace = <<>>
CanStep == Len(trace) < MaximumSteps
Accept(event) ==
    /\ CanStep /\ generatedAt' = GenerationValue(event, clock)
    /\ loaded' = TRUE /\ alert' = (clock - generatedAt' > Limit)
    /\ ageMinutes' = ElapsedMinutes(clock, generatedAt')
    /\ trace' = Append(trace, event) /\ UNCHANGED clock
Ignore(event) ==
    /\ CanStep /\ trace' = Append(trace, event)
    /\ UNCHANGED <<clock, loaded, generatedAt, alert, ageMinutes>>
Observe(event) ==
    /\ CanStep /\ clock' = ClockValue(event)
    /\ alert' = (loaded /\ clock' - generatedAt > Limit)
    /\ ageMinutes' = IF loaded THEN ElapsedMinutes(clock', generatedAt) ELSE 0
    /\ trace' = Append(trace, event) /\ UNCHANGED <<loaded, generatedAt>>
Next == (\E event \in AcceptedEvents: Accept(event))
        \/ (\E event \in IgnoredEvents: Ignore(event))
        \/ (\E event \in ClockEvents: Observe(event))
Spec == Init /\ [][Next]_variables

Latest(indices) == CHOOSE latest \in indices: \A index \in indices: latest >= index
ClockIndices(index) == {position \in 1..index: trace[position] \in ClockEvents}
ClockAt(index) == IF ClockIndices(index) = {} THEN 0
                  ELSE ClockValue(trace[Latest(ClockIndices(index))])
AcceptedIndices == {index \in DOMAIN trace: trace[index] \in AcceptedEvents}
ExpectedGeneration == IF AcceptedIndices = {} THEN 0
    ELSE LET index == Latest(AcceptedIndices)
         IN GenerationValue(trace[index], ClockAt(index))

TypeOK == /\ clock \in {0, Limit, Limit + 1, 402 * Minute}
          /\ loaded \in BOOLEAN /\ alert \in BOOLEAN
          /\ generatedAt \in {0, 1, Limit, Limit + 1, Limit + 2,
                              402 * Minute, 402 * Minute + 1}
          /\ ageMinutes \in 0..402 /\ trace \in Seq(Events)
ClockMatchesHistory == clock = ClockAt(Len(trace))
OnlyAcceptedSnapshotsReplace == loaded = (AcceptedIndices # {})
                                /\ generatedAt = ExpectedGeneration
AlertMatchesDisplayedEvidence == alert =
    (AcceptedIndices # {} /\ ClockAt(Len(trace)) - ExpectedGeneration > Limit)
AgeMatchesDisplayedEvidence == ageMinutes =
    IF AcceptedIndices = {} THEN 0
    ELSE ElapsedMinutes(ClockAt(Len(trace)), ExpectedGeneration)
UnloadedHasNoAlert == ~loaded => ~alert
ExactBoundaryHasNoAlert == loaded /\ clock - generatedAt = Limit => ~alert
=============================================================================
