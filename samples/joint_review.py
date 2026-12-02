from tests.support import ServiceCase


class JointReviewExample(ServiceCase):
    def open_group(self):
        self.add_track()
        self.publish([["A"], ["B"]])
        self.page = self.open_page(1)
        return self.ok("joint-review", film_id=self.film, edition=1, request_id="J")

    def proof(self, name, units, *seats):
        return self.ok("review-proof", page_id=self.page["page_id"], unit_ids=units,
                       seats=list(seats), request_id=name)

    def claim(self, seat, name):
        return self.ok("joint-claim", film_id=self.film, seat=seat, request_id=name)

    def withdraw(self, proof_id):
        return self.request("review-proof-return", film_id=self.film, proof_id=proof_id,
                            request_id="return-" + proof_id)

    def test_two_seats_seal_opening_edition(self):
        self.open_group()
        self.proof("G", [1, 2], "text", "easy")
        self.proof("E1", [1], "easy")
        status, _ = self.request("joint-claim", film_id=self.film, seat="text", request_id="CT")
        self.assertEqual(409, status)
        self.proof("T1", [1], "text")
        self.proof("T2", [2], "text")
        first = self.claim("text", "CT")

        status, pending = self.request("seal", film_id=self.film, request_id="S")
        self.assertEqual(202, status)
        self.assertEqual(["easy"], pending["missing_seats"])
        self.assertIs(pending["missing_evidence"], False)
        self.error(404, "unknown_request", "lookup", film_id=self.film, request_id="S")
        self.assertEqual(409, self.withdraw("G")[0])

        self.publish([["B", "A"]])
        new_page = self.open_page(2)
        status, _ = self.request("review-proof", page_id=new_page["page_id"], unit_ids=[1],
                                 seats=["easy"], request_id="other-edition")
        self.assertEqual(409, status)
        second = self.claim("easy", "CE")
        sealed = self.seal("S")
        self.assertEqual(1, sealed["edition"])
        self.assertEqual([["A"], ["B"]], [unit["segment_ids"] for unit in sealed["units"]])
        joint = sealed["joint_review"]
        self.assertEqual({"text": first, "easy": second}, joint["claims"])
        used = joint["proof_ids_by_seat"]
        self.assertCountEqual(["T1", "T2"], used["text"])
        self.assertIn(set(used["easy"]), ({"G"}, {"G", "E1"}))
        self.assertEqual(len(set(used["easy"])), len(used["easy"]))
        self.restart()
        self.assertEqual(first, self.claim("text", "CT"))
        self.assertEqual(sealed, self.seal("S"))
        self.assertEqual(sealed, self.lookup("S"))
        self.assertEqual({**sealed, "request_id": "copy"}, self.seal("copy"))
        status, _ = self.request("joint-claim", film_id=self.film, seat="easy", request_id="CT")
        self.assertEqual(409, status)

    def test_withdrawal_after_first_claim(self):
        group = self.open_group()
        self.proof("G", [1, 2], "text", "easy")
        self.proof("T1", [1], "text")
        self.proof("T2", [2], "text")
        self.proof("T3", [1, 2], "text")
        first = self.claim("text", "CT")
        self.assertEqual(409, self.withdraw("G")[0])
        if group["policy"] == "fixed":
            victim = first["proof_ids"][0]
            expected_status = 409
        else:
            self.assertEqual("deferred", group["policy"])
            self.assertIsNone(first["proof_ids"])
            victim = "T3"
            expected_status = 200
        original = self.lookup(victim)
        self.assertEqual(expected_status, self.withdraw(victim)[0])
        self.assertEqual(original, self.lookup(victim))
        readback = self.ok("joint-review-status", film_id=self.film)
        valid_ids = {proof["proof_id"] for proof in readback["valid_proofs"]}
        self.assertEqual(expected_status == 409, victim in valid_ids)
        self.assertEqual({"text": first}, readback["claims"])
        self.claim("easy", "CE")
        used = self.seal("S")["joint_review"]["proof_ids_by_seat"]
        self.assertEqual(["G"], used["easy"])
        if group["policy"] == "fixed":
            self.assertCountEqual(first["proof_ids"], used["text"])
        else:
            self.assertCountEqual(["T1", "T2"], used["text"])
