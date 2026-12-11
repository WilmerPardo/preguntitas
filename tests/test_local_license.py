import os
import unittest
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from infrastructure.windows_local_license import LocalLicense, WindowsLocalLicense
from local_license import issue_code, issue_initial_code, verify_code


class LocalLicenseTests(unittest.TestCase):
    def test_shared_code_activates_once_per_installation(self):
        signer = Ed25519PrivateKey.generate()
        code, uses = issue_initial_code(signer)
        self.assertEqual(uses, 55)
        self.assertEqual(issue_initial_code(signer), (code, uses))
        for _ in range(2):
            device = uuid4().hex
            self.assertEqual(verify_code(code, signer.public_key(), device, 1), 55)
            with self.assertRaisesRegex(ValueError, "ya se usó"):
                verify_code(code, signer.public_key(), device, 2)

    def test_codes_are_bound_to_one_installation_and_recharge_number(self):
        signer = Ed25519PrivateKey.generate()
        verifier = signer.public_key()
        license = LocalLicense(uuid4().hex)
        code, uses = issue_code(license.request, signer)
        self.assertEqual(uses, 55)
        another = LocalLicense(uuid4().hex)
        self.assertEqual(verify_code(f"Tu código es *{code}*", verifier, license.device, 1), 55)
        with self.assertRaises(ValueError):
            verify_code(code, verifier, another.device, 1)
        with self.assertRaises(ValueError):
            verify_code(code, verifier, license.device, 2)
        modified = code[:8] + ("A" if code[8] != "A" else "B") + code[9:]
        with self.assertRaises(ValueError):
            verify_code(modified, verifier, license.device, 1)
        recharge, uses = issue_code(replace(license, sequence=1).request, signer)
        self.assertEqual(uses, 50)
        self.assertEqual(verify_code(recharge, verifier, license.device, 2), 50)
        with self.assertRaises(ValueError):
            verify_code(recharge, verifier, another.device, 2)
        with self.assertRaises(ValueError):
            verify_code(recharge, verifier, license.device, 1)
        with self.assertRaises(ValueError):
            verify_code(recharge, verifier, license.device, 3)
        next_recharge, uses = issue_code(replace(license, sequence=2).request, signer)
        self.assertEqual(uses, 50)
        self.assertEqual(verify_code(next_recharge, verifier, license.device, 3), 50)

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_token_and_balance_survive_restart_in_encrypted_storage(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"LOCALAPPDATA": directory}):
            vault = WindowsLocalLicense()
            initial = vault.load()
            self.assertEqual(vault.load(), initial)
            active = replace(initial, sequence=2, remaining=393, token="fixture-provider-token")
            vault.save(active)
            self.assertNotIn(active.token.encode(), vault.path.read_bytes())
            self.assertEqual(WindowsLocalLicense().load(), active)
