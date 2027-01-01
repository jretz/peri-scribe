---------------------------- MODULE YearRollover ----------------------------
EXTENDS Naturals, Sequences
VARIABLES owner, seed, snapshots, initialized, finished, uploaded, closed, live,
          receipt, archive, parts
vars == <<owner, seed, snapshots, initialized, finished, uploaded, closed, live,
          receipt, archive, parts>>
logs == <<receipt, archive, parts>>
years == <<owner, seed, snapshots, initialized, finished, uploaded, closed, live>>

Init ==
    /\ owner = "none" /\ seed = FALSE /\ snapshots = {}
    /\ initialized = FALSE /\ finished = FALSE /\ uploaded = FALSE
    /\ closed = FALSE /\ live = 0
    /\ receipt = FALSE /\ archive = <<0>> /\ parts = <<1,1>>

\* Prior and current leases in calendar order exclude competing live invocations.
Start ==
    /\ owner = "none" /\ owner' = "run"
    /\ UNCHANGED <<seed,snapshots,initialized,finished,uploaded,closed,live>>
Release ==
    /\ owner = "run" /\ owner' = "none"
    /\ UNCHANGED <<seed,snapshots,initialized,finished,uploaded,closed,live>>
Seed ==
    /\ ~seed /\ seed' = TRUE
    /\ UNCHANGED <<snapshots,initialized,finished,uploaded,closed,live>>
Save ==
    /\ seed /\ \E i \in 1..2 : snapshots' = snapshots \cup {i}
    /\ UNCHANGED <<seed,initialized,finished,uploaded,closed,live>>
Complete ==
    /\ snapshots = {1,2} /\ initialized' = TRUE
    /\ UNCHANGED <<seed,snapshots,finished,uploaded,closed,live>>
Publish ==
    /\ initialized /\ live' = 1
    /\ UNCHANGED <<seed,snapshots,initialized,finished,uploaded,closed>>
Finish ==
    /\ finished' = TRUE
    /\ UNCHANGED <<seed,snapshots,initialized,uploaded,closed,live>>
UploadOld ==
    /\ finished /\ uploaded' = TRUE
    /\ UNCHANGED <<seed,snapshots,initialized,finished,closed,live>>
Close ==
    /\ uploaded /\ closed' = TRUE
    /\ UNCHANGED <<seed,snapshots,initialized,finished,uploaded,live>>
Work ==
    /\ owner = "run" /\ UNCHANGED owner
    /\ (Seed \/ Save \/ Complete \/ Publish \/ Finish \/ UploadOld \/ Close)

\* A crash can leave any prefix of these writes. Restart derives the next step
\* from the receipt and the identity of the archive at the public path.
Compact ==
    \/ /\ ~receipt /\ parts # <<>> /\ receipt' = TRUE /\ UNCHANGED <<archive,parts>>
    \/ /\ receipt /\ Len(archive) = 1 /\ archive' = archive \o parts
       /\ UNCHANGED <<receipt,parts>>
    \/ /\ receipt /\ Len(archive) = 3 /\ parts # <<>>
       /\ parts' = Tail(parts) /\ UNCHANGED <<receipt,archive>>
    \/ /\ receipt /\ parts = <<>> /\ receipt' = FALSE /\ UNCHANGED <<archive,parts>>
Next == ((Start \/ Release \/ Work) /\ UNCHANGED logs) \/ (Compact /\ UNCHANGED years)
Spec == Init /\ [][Next]_vars
CompleteInputs == (snapshots # {} => seed) /\ (initialized => snapshots = {1,2})
Publication == (live = 1 => initialized) /\ (closed => uploaded) /\ (uploaded => finished)
OrderedRecords ==
    (IF receipt /\ Len(archive) = 3 THEN archive ELSE archive \o parts) = <<0,1,1>>
=============================================================================
