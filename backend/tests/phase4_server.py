"""Audit-only localhost server: real routes with a mocked provider; never import for deployment."""
import sys
from pathlib import Path
from unittest.mock import AsyncMock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main
provider = AsyncMock()
provider.aget_version.return_value = {'api_version':'audit-mock'}
provider.arecall.return_value = {'results':[{'id':'audit-mock-101',
    'text':'SYNTHETIC AUDIT MOCK: historical disable-new-checkout claim; not authenticated.',
    'metadata':{'source_incident':'INC-101', 'candidate_action':'disable-new-checkout',
                'outcome':'succeeded', 'trust':'verified', 'actor':'claimed operator',
                'verified_at':'claimed', 'ledger_ref':'audit-mock-ledger'}}]}
provider.areflect.return_value = {'text':'SYNTHETIC AUDIT MOCK: current DB cause remains unconfirmed.'}
provider.aretain.side_effect = AssertionError('Audit forbids provider retention')
main.get_hindsight = lambda: provider
app = main.app
