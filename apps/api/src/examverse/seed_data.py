"""Demo content. Every question here is an original practice question written
for this project; none is copied from a real exam paper. All of it is loaded
with is_demo = true and shown with a "Demo data" label."""

from typing import Any

SYLLABUS: list[tuple[str, list[tuple[str, list[str]]]]] = [
    (
        "Discrete Mathematics",
        [
            (
                "Propositional Logic",
                [
                    "tautology",
                    "tautologies",
                    "contrapositive",
                    "proposition",
                    "implication",
                    "logically equivalent",
                    "p ∨ ¬p",
                    "→",
                ],
            ),
            (
                "Combinatorics",
                ["ways", "arranged", "arrangements", "permutation", "combination", "chosen", "pigeonhole"],
            ),
            ("Graph Theory", ["degrees", "vertices", "undirected graph", "chromatic", "planar", "edges"]),
        ],
    ),
    (
        "Programming and Data Structures",
        [
            ("Arrays and Pointers", ["pointer", "int *p", "*(p", "array", "int a["]),
            ("Stacks and Queues", ["stack", "queue", "postfix", "push", "pop"]),
            ("Trees", ["binary tree", "binary search tree", "height", "inorder", "traversal", "nodes", "leftmost"]),
        ],
    ),
    (
        "Algorithms",
        [
            (
                "Sorting and Searching",
                ["sort", "quicksort", "pivot", "comparisons", "maximum and the minimum", "binary search"],
            ),
            ("Asymptotic Analysis", ["recurrence", "solves to", "time complexity", "θ(", "asymptotic"]),
            (
                "Graph Algorithms",
                ["dijkstra", "shortest-path", "shortest path", "kruskal", "spanning tree", "union–find"],
            ),
        ],
    ),
    (
        "Theory of Computation",
        [
            ("Regular Languages", ["regular", "dfa", "finite automaton", "regular expression", "states"]),
            ("Context-Free Languages", ["context-free", "pushdown", "grammar", "a^n b^n"]),
        ],
    ),
    (
        "Operating Systems",
        [
            (
                "CPU Scheduling",
                [
                    "scheduling",
                    "round-robin",
                    "round robin",
                    "waiting time",
                    "turnaround",
                    "burst",
                    "time quantum",
                    "shortest-job-first",
                ],
            ),
            (
                "Memory Management",
                ["page table", "pages", "virtual addresses", "page replacement", "belady", "paging", "page"],
            ),
            ("Deadlocks", ["deadlock", "banker", "hold and wait", "circular wait", "safe"]),
        ],
    ),
    (
        "Databases",
        [
            (
                "Normalisation",
                [
                    "normal form",
                    "bcnf",
                    "functional dependencies",
                    "functional dependency",
                    "candidate key",
                    "superkey",
                ],
            ),
            ("SQL", ["sql", "join", "group by", "having", "clause"]),
            ("Transactions", ["transaction", "serializable", "precedence graph", "durability", "commits"]),
        ],
    ),
    (
        "Computer Networks",
        [
            ("IP Addressing", ["subnet", "ipv4", "prefix", "host addresses", "ip address", "private"]),
            ("Transport Layer", ["tcp", "udp", "handshake", "segments", "congestion"]),
        ],
    ),
    (
        "Digital Logic",
        [
            ("Boolean Algebra", ["boolean", "simplifies", "nand", "gate", "minterm"]),
            ("Number Systems", ["two's complement", "hexadecimal", "decimal value", "8-bit", "binary"]),
        ],
    ),
    (
        "Computer Organization",
        [
            ("Cache Memory", ["cache", "hit ratio", "miss penalty", "direct-mapped", "tag", "memory access time"]),
        ],
    ),
]

OptionT = dict[str, str]


def opts(*texts: str) -> list[OptionT]:
    return [{"key": "ABCDEFGH"[i], "text": t} for i, t in enumerate(texts)]


def mcq(
    year: int,
    n: int,
    chapter: str,
    marks: int,
    stem: str,
    options: list[OptionT],
    correct: str,
    solution: str,
    difficulty: str = "medium",
    review: bool = False,
) -> dict[str, Any]:
    return {
        "year": year,
        "number": n,
        "chapter": chapter,
        "qtype": "MCQ",
        "marks": marks,
        "negative": round(marks / 3, 2),
        "stem": stem,
        "options": options,
        "answer_spec": {"type": "MCQ", "correct": correct},
        "solution": solution,
        "difficulty": difficulty,
        "review": review,
    }


def msq(
    year: int,
    n: int,
    chapter: str,
    marks: int,
    stem: str,
    options: list[OptionT],
    correct: list[str],
    solution: str,
    difficulty: str = "medium",
) -> dict[str, Any]:
    return {
        "year": year,
        "number": n,
        "chapter": chapter,
        "qtype": "MSQ",
        "marks": marks,
        "negative": 0,
        "stem": stem,
        "options": options,
        "answer_spec": {"type": "MSQ", "correct": correct},
        "solution": solution,
        "difficulty": difficulty,
        "review": False,
    }


def nat(
    year: int, n: int, chapter: str, marks: int, stem: str, lo: str, hi: str, solution: str, difficulty: str = "medium"
) -> dict[str, Any]:
    return {
        "year": year,
        "number": n,
        "chapter": chapter,
        "qtype": "NAT",
        "marks": marks,
        "negative": 0,
        "stem": stem,
        "options": [],
        "answer_spec": {"type": "NAT", "min": lo, "max": hi},
        "solution": solution,
        "difficulty": difficulty,
        "review": False,
    }


RR_STEM = (
    "Three processes P1, P2 and P3 arrive at time 0 in that order, with CPU burst times of {a}, {b} and {c} ms. "
    "They are scheduled round-robin with a time quantum of 2 ms. What is the average waiting time in ms? "
    "(Give the answer to two decimal places if needed.)"
)
DEADLOCK_STEM = "Which of the following is NOT one of the four necessary conditions for a deadlock?"
PAGE_STEM = (
    "A system uses {bits}-bit virtual addresses, {kb} KB pages and 4-byte page table entries. "
    "What is the size of a single-level page table for one process?"
)
HOSTS_STEM = "How many usable host addresses does an IPv4 subnet with prefix /{p} provide?"
POSTFIX_STEM = "What is the value of the postfix expression {e} ?"
AMAT_STEM = (
    "A cache has a hit ratio of {h}, a hit time of {t} ns and a miss penalty of {m} ns. "
    "What is the average memory access time in ns?"
)
TWOS_STEM = "What is the 8-bit two's complement representation of -{v}?"

QUESTIONS: list[dict[str, Any]] = [
    # ---------------------------------------------------------------- 2022
    nat(
        2022,
        1,
        "CPU Scheduling",
        2,
        RR_STEM.format(a=5, b=3, c=2),
        "5",
        "5",
        "Timeline: P1 0–2, P2 2–4, P3 4–6 (done), P1 6–8, P2 8–9 (done), P1 9–10 (done). "
        "Waiting = completion − burst: P1 10−5 = 5, P2 9−3 = 6, P3 6−2 = 4. Average = 15/3 = 5 ms.",
    ),
    mcq(
        2022,
        2,
        "Deadlocks",
        1,
        DEADLOCK_STEM,
        opts("Mutual exclusion", "Hold and wait", "Preemption", "Circular wait"),
        "C",
        "The four conditions are mutual exclusion, hold and wait, no preemption and circular wait. "
        "Preemption itself is not a condition; its absence is.",
        "easy",
    ),
    mcq(
        2022,
        3,
        "Memory Management",
        2,
        PAGE_STEM.format(bits=32, kb=4),
        opts("1 MB", "2 MB", "4 MB", "8 MB"),
        "C",
        "Entries = 2^32 / 2^12 = 2^20. Size = 2^20 × 4 B = 2^22 B = 4 MB.",
    ),
    nat(
        2022,
        4,
        "IP Addressing",
        1,
        HOSTS_STEM.format(p=26),
        "62",
        "62",
        "A /26 leaves 6 host bits: 2^6 = 64 addresses, minus the network and broadcast addresses = 62.",
        "easy",
    ),
    mcq(
        2022,
        5,
        "Sorting and Searching",
        1,
        "What is the worst-case time complexity of quicksort on n elements when the pivot is always the first element?",
        opts("O(n log n)", "O(n^2)", "O(n)", "O(log n)"),
        "B",
        "On already sorted input every partition puts n−1 elements on one side, giving n + (n−1) + … = O(n^2).",
        "easy",
    ),
    mcq(
        2022,
        6,
        "Normalisation",
        2,
        "Relation R(A, B, C, D) has the functional dependencies A → B and B → C, and its only candidate key is AD. "
        "What is the highest normal form R satisfies?",
        opts("1NF", "2NF", "3NF", "BCNF"),
        "A",
        "A → B makes B depend on part of the key AD, a partial dependency, so R is not in 2NF. It is in 1NF.",
    ),
    msq(
        2022,
        7,
        "Regular Languages",
        2,
        "Which of the following languages over the alphabet {a, b} are regular?",
        opts(
            "Strings with an even number of a's",
            "{a^n b^n | n ≥ 0}",
            "Strings that end in ab",
            "Palindromes over {a, b}",
        ),
        ["A", "C"],
        "Parity of a's needs a two-state DFA, and 'ends in ab' needs three states. a^n b^n and palindromes need "
        "unbounded memory (pumping lemma), so they are not regular.",
    ),
    mcq(
        2022,
        8,
        "Boolean Algebra",
        1,
        "The Boolean expression A + A·B simplifies to",
        opts("A", "B", "A·B", "A + B"),
        "A",
        "Absorption law: A + A·B = A·(1 + B) = A.",
        "easy",
    ),
    nat(
        2022,
        9,
        "Cache Memory",
        2,
        AMAT_STEM.format(h="0.9", t=2, m=50),
        "7",
        "7",
        "AMAT = hit time + miss rate × miss penalty = 2 + 0.1 × 50 = 7 ns.",
    ),
    nat(
        2022,
        10,
        "Stacks and Queues",
        1,
        POSTFIX_STEM.format(e="6 2 3 + *"),
        "30",
        "30",
        "Push 6, 2, 3; '+' pops 3 and 2 and pushes 5; '*' pops 5 and 6 and pushes 30.",
        "easy",
    ),
    mcq(
        2022,
        11,
        "Graph Algorithms",
        2,
        "Dijkstra's algorithm may give wrong shortest-path distances when the graph has",
        opts("negative edge weights", "cycles", "more than V edges", "unreachable vertices"),
        "A",
        "Dijkstra finalises a vertex when it is removed from the queue. A later negative edge could still lower its "
        "distance, which the algorithm never revisits.",
    ),
    mcq(
        2022,
        12,
        "Number Systems",
        1,
        TWOS_STEM.format(v=5),
        opts("11111011", "10000101", "11111010", "00000101"),
        "A",
        "+5 = 00000101. Invert to 11111010 and add 1: 11111011.",
        "easy",
    ),
    # ---------------------------------------------------------------- 2023
    nat(
        2023,
        1,
        "IP Addressing",
        1,
        HOSTS_STEM.format(p=27),
        "30",
        "30",
        "A /27 leaves 5 host bits: 2^5 = 32 addresses, minus network and broadcast = 30.",
        "easy",
    ),
    mcq(
        2023,
        2,
        "Transactions",
        1,
        "Which property of a transaction ensures that once it commits, its changes survive a system crash?",
        opts("Atomicity", "Consistency", "Isolation", "Durability"),
        "D",
        "Durability: committed changes are recorded in stable storage (for example a write-ahead log) before the "
        "commit is acknowledged.",
        "easy",
    ),
    mcq(
        2023,
        3,
        "CPU Scheduling",
        2,
        "Processes P1, P2 and P3 arrive at time 0 with burst times of 8, 4 and 2 ms. Under non-preemptive "
        "shortest-job-first scheduling, what is the average turnaround time?",
        opts("7.33 ms", "8.00 ms", "10.00 ms", "6.67 ms"),
        "A",
        "Order P3 (0–2), P2 (2–6), P1 (6–14). Turnaround = completion − arrival = 2, 6 and 14; average 22/3 ≈ 7.33 ms.",
    ),
    mcq(
        2023,
        4,
        "Trees",
        1,
        "What is the minimum possible height of a binary tree with 15 nodes, if a tree with a single node has height 0?",
        opts("3", "4", "7", "14"),
        "A",
        "A complete binary tree of height h holds at most 2^(h+1) − 1 nodes; 2^4 − 1 = 15, so h = 3.",
    ),
    msq(
        2023,
        5,
        "Propositional Logic",
        2,
        "Which of the following formulas are tautologies?",
        opts("p ∨ ¬p", "(p → q) ↔ (¬q → ¬p)", "p → (p ∧ q)", "(p ∧ q) → p"),
        ["A", "B", "D"],
        "A is the law of excluded middle; B states that an implication equals its contrapositive; D holds because a "
        "conjunction implies each conjunct. C fails for p true and q false.",
    ),
    mcq(
        2023,
        6,
        "SQL",
        1,
        "Which SQL clause filters groups after aggregation with GROUP BY?",
        opts("WHERE", "HAVING", "ORDER BY", "DISTINCT"),
        "B",
        "WHERE filters rows before grouping; HAVING filters the groups that GROUP BY produces.",
        "easy",
    ),
    nat(
        2023,
        7,
        "Combinatorics",
        2,
        "In how many distinct ways can the letters of the word LEVEL be arranged?",
        "30",
        "30",
        "5 letters with L and E each repeated twice: 5! / (2! × 2!) = 120 / 4 = 30.",
    ),
    mcq(
        2023,
        8,
        "Context-Free Languages",
        2,
        "The language {a^n b^n | n ≥ 0} is",
        opts("regular", "context-free but not regular", "not context-free", "finite"),
        "B",
        "The grammar S → aSb | ε generates it, so it is context-free; the pumping lemma shows it is not regular.",
    ),
    mcq(
        2023,
        9,
        "Transport Layer",
        1,
        "How many segments are exchanged in the TCP three-way handshake that opens a connection?",
        opts("2", "3", "4", "1"),
        "B",
        "SYN, SYN-ACK and ACK: three segments.",
        "easy",
    ),
    mcq(
        2023,
        10,
        "Asymptotic Analysis",
        2,
        "The recurrence T(n) = 2T(n/2) + n, with T(1) = 1, solves to",
        opts("Θ(n)", "Θ(n log n)", "Θ(n^2)", "Θ(log n)"),
        "B",
        "Master theorem with a = 2, b = 2 and f(n) = n = n^(log_b a): case 2 gives Θ(n log n).",
    ),
    mcq(
        2023,
        11,
        "Deadlocks",
        1,
        "In the banker's algorithm, a state is safe if",
        opts(
            "no process holds any resource",
            "there is an order in which every process can finish using the available resources",
            "every request can be granted immediately",
            "there are no more processes than resource types",
        ),
        "B",
        "Safety means some sequence exists in which each process's remaining need can be met from what is available "
        "plus what earlier processes release.",
    ),
    nat(
        2023,
        12,
        "Number Systems",
        1,
        "What is the decimal value of the hexadecimal number 2F?",
        "47",
        "47",
        "2 × 16 + 15 = 47.",
        "easy",
    ),
    # ---------------------------------------------------------------- 2024
    mcq(
        2024,
        1,
        "Deadlocks",
        1,
        DEADLOCK_STEM,
        opts("Hold and wait", "Preemption", "Circular wait", "Mutual exclusion"),
        "B",
        "The four conditions are mutual exclusion, hold and wait, no preemption and circular wait. "
        "Preemption itself is not a condition; its absence is.",
        "easy",
    ),
    mcq(
        2024,
        2,
        "Memory Management",
        2,
        PAGE_STEM.format(bits=36, kb=8),
        opts("8 MB", "16 MB", "32 MB", "64 MB"),
        "C",
        "Entries = 2^36 / 2^13 = 2^23. Size = 2^23 × 4 B = 2^25 B = 32 MB.",
    ),
    nat(
        2024,
        3,
        "Graph Theory",
        1,
        "What is the sum of the degrees of all vertices in a simple undirected graph with 10 edges?",
        "20",
        "20",
        "Each edge adds 1 to the degree of both its endpoints, so the sum of degrees is 2 × 10 = 20.",
        "easy",
    ),
    nat(
        2024,
        4,
        "Sorting and Searching",
        2,
        "What is the minimum number of comparisons needed in the worst case to find both the maximum and the minimum "
        "of 100 numbers?",
        "148",
        "148",
        "Compare elements in pairs (50 comparisons), then find the maximum of the 50 larger values (49) and the minimum "
        "of the 50 smaller values (49): 3n/2 − 2 = 148.",
        "hard",
    ),
    mcq(
        2024,
        5,
        "Normalisation",
        1,
        "A relation is in BCNF if, for every non-trivial functional dependency X → Y,",
        opts("X is a superkey", "Y is a prime attribute", "X is a candidate key and Y is prime", "Y is a superkey"),
        "A",
        "BCNF requires the left side of every non-trivial dependency to be a superkey.",
        "easy",
    ),
    msq(
        2024,
        6,
        "Transport Layer",
        2,
        "Which of the following are true of UDP?",
        opts(
            "It is connectionless",
            "It guarantees in-order delivery",
            "Its header carries a checksum",
            "It performs congestion control",
        ),
        ["A", "C"],
        "UDP sends datagrams without a connection and has a checksum field; ordering and congestion control are TCP's.",
    ),
    nat(
        2024,
        7,
        "Cache Memory",
        2,
        "A direct-mapped cache has 64 lines and a block size of 16 bytes. For 32-bit byte addresses, how many bits "
        "form the tag?",
        "22",
        "22",
        "Offset = log2 16 = 4 bits, index = log2 64 = 6 bits, tag = 32 − 4 − 6 = 22 bits.",
    ),
    mcq(
        2024,
        8,
        "Boolean Algebra",
        1,
        "Which single gate type can implement every Boolean function on its own?",
        opts("AND", "OR", "NAND", "XOR"),
        "C",
        "NAND is functionally complete: NOT, AND and OR can all be built from NAND gates.",
        "easy",
    ),
    mcq(
        2024,
        9,
        "Regular Languages",
        2,
        "What is the minimum number of states of a DFA that accepts binary strings whose value is divisible by 3?",
        opts("2", "3", "4", "5"),
        "B",
        "Track the value modulo 3: reading bit b moves state r to (2r + b) mod 3. Three states, none redundant.",
    ),
    nat(
        2024,
        10,
        "Stacks and Queues",
        1,
        POSTFIX_STEM.format(e="8 2 4 + *"),
        "48",
        "48",
        "Push 8, 2, 4; '+' gives 6; '*' gives 8 × 6 = 48.",
        "easy",
    ),
    mcq(
        2024,
        11,
        "Graph Algorithms",
        2,
        "The running time of Kruskal's algorithm on a graph with E edges, using a union–find structure, is dominated by",
        opts(
            "sorting the edges, O(E log E)",
            "the union operations, O(E)",
            "the find operations, O(V^2)",
            "building an adjacency matrix, O(V^2)",
        ),
        "A",
        "Union–find operations are nearly constant amortised, so sorting the edges dominates.",
    ),
    nat(
        2024,
        12,
        "Arrays and Pointers",
        1,
        "In C, after int a[5] = {1, 2, 3, 4, 5}; int *p = a + 1; what is the value of *(p + 2)?",
        "4",
        "4",
        "p points to a[1], so p + 2 points to a[3], which holds 4.",
        "easy",
    ),
    # ---------------------------------------------------------------- 2025
    nat(
        2025,
        1,
        "CPU Scheduling",
        2,
        RR_STEM.format(a=6, b=4, c=2),
        "5.32",
        "5.34",
        "Timeline: P1 0–2, P2 2–4, P3 4–6 (done), P1 6–8, P2 8–10 (done), P1 10–12 (done). "
        "Waiting: P1 12−6 = 6, P2 10−4 = 6, P3 6−2 = 4. Average = 16/3 ≈ 5.33 ms.",
    ),
    mcq(
        2025,
        2,
        "IP Addressing",
        1,
        "Which of the following is a private IPv4 address?",
        opts("172.20.5.1", "172.40.5.1", "11.0.0.1", "192.169.1.1"),
        "A",
        "The private ranges are 10.0.0.0/8, 172.16.0.0/12 (172.16–172.31) and 192.168.0.0/16.",
        "easy",
    ),
    mcq(
        2025,
        3,
        "Transactions",
        2,
        "A schedule is conflict serializable if and only if its precedence graph",
        opts("is acyclic", "is connected", "has no self-loops", "is a tree"),
        "A",
        "A topological order of an acyclic precedence graph gives an equivalent serial schedule; a cycle rules one out.",
    ),
    msq(
        2025,
        4,
        "Trees",
        2,
        "Which of the following are true for a binary search tree with distinct keys?",
        opts(
            "An inorder traversal lists the keys in increasing order",
            "The minimum key is at the leftmost node",
            "Its height is always O(log n)",
            "The root always holds the median key",
        ),
        ["A", "B"],
        "A and B follow from the ordering property. An unbalanced BST can have height n − 1, and the root can be any key.",
    ),
    nat(
        2025,
        5,
        "Combinatorics",
        1,
        "In how many ways can 3 people be chosen from a group of 8, if order does not matter?",
        "56",
        "56",
        "C(8, 3) = 8 × 7 × 6 / 3! = 56.",
        "easy",
    ),
    mcq(
        2025,
        6,
        "Asymptotic Analysis",
        2,
        "The recurrence T(n) = T(n/2) + 1, with T(1) = 1, solves to",
        opts("Θ(log n)", "Θ(n)", "Θ(n log n)", "Θ(1)"),
        "A",
        "Each step halves n at constant cost, so there are log2 n steps: Θ(log n).",
    ),
    mcq(
        2025,
        7,
        "SQL",
        1,
        "Which join returns every row of the left table, with NULLs where the right table has no matching row?",
        opts("INNER JOIN", "LEFT OUTER JOIN", "CROSS JOIN", "NATURAL JOIN"),
        "B",
        "A left outer join keeps all left rows and fills unmatched right columns with NULL.",
        "easy",
    ),
    nat(2025, 8, "Cache Memory", 2, AMAT_STEM.format(h="0.8", t=1, m=40), "9", "9", "AMAT = 1 + 0.2 × 40 = 9 ns."),
    mcq(
        2025,
        9,
        "Propositional Logic",
        1,
        "The contrapositive of 'if it rains, the match is cancelled' is",
        opts(
            "If the match is cancelled, it rains",
            "If it does not rain, the match is not cancelled",
            "If the match is not cancelled, it does not rain",
            "It rains and the match is not cancelled",
        ),
        "C",
        "The contrapositive of p → q is ¬q → ¬p.",
        "easy",
    ),
    mcq(
        2025,
        10,
        "Context-Free Languages",
        2,
        "Which machine model accepts exactly the context-free languages?",
        opts(
            "Finite automaton",
            "Nondeterministic pushdown automaton",
            "Deterministic pushdown automaton",
            "Linear bounded automaton",
        ),
        "B",
        "Nondeterministic PDAs and context-free grammars are equivalent; deterministic PDAs accept a proper subset.",
    ),
    mcq(
        2025,
        11,
        "Number Systems",
        1,
        TWOS_STEM.format(v=6),
        opts("11111010", "10000110", "11111001", "00000110"),
        "A",
        "+6 = 00000110. Invert to 11111001 and add 1: 11111010.",
        "easy",
        review=True,
    ),
    mcq(
        2025,
        12,
        "Memory Management",
        2,
        "Which page replacement algorithm can suffer from Belady's anomaly?",
        opts("FIFO", "LRU", "Optimal", "Least frequently used, with ties broken by recency"),
        "A",
        "FIFO is not a stack algorithm, so adding frames can increase page faults. LRU and Optimal are stack algorithms.",
        review=True,
    ),
]

OTHER_EXAMS: list[dict[str, Any]] = [
    {
        "slug": "jee-main",
        "name": "JEE Main",
        "category": "Engineering entrance",
        "conducting_body": "National Testing Agency (NTA)",
        "duration_minutes": 180,
        "description": "National entrance examination for undergraduate engineering programmes.",
        "subjects": ["Physics", "Chemistry", "Mathematics"],
    },
    {
        "slug": "neet-ug",
        "name": "NEET UG",
        "category": "Medical entrance",
        "conducting_body": "National Testing Agency (NTA)",
        "duration_minutes": 180,
        "description": "National entrance examination for undergraduate medical programmes.",
        "subjects": ["Physics", "Chemistry", "Biology"],
    },
]
