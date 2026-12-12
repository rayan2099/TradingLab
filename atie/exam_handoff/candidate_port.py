"""Forwardable binding seam for a Sonnet-side synthetic run. No provider construction."""
from pathlib import Path
import inspect

CALLBACKS=('open','on_method_ack','on_comparison_card','on_final_ack')

def describe(factory_class,session):
    return {'factory':str(inspect.signature(factory_class)),
            **{name:str(inspect.signature(getattr(session,name))) for name in CALLBACKS}}

def bind_dummy(root,alias,offline_model,view,view_digest,market_rpc,*,factory_class=None):
    """root must be a fresh scratch path. Always run offline in a separate process."""
    if not alias.startswith('DUMMY_') or getattr(offline_model,'synthetic_only',False) is not True:
        raise RuntimeError('HOLD')
    if any(Path(root).iterdir()): raise RuntimeError('fresh root required')
    if factory_class is None:
        from atie.exam_wire_run import CandidateFactory
        factory_class=CandidateFactory
    # The offline substitute must implement the BudgetedModel surface and return canned bytes.
    return factory_class(root,offline_model,view,view_digest,market_service=market_rpc).session(alias)
