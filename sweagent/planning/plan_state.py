from dataclasses import dataclass, field
import re
from sweagent.schemas import PlanStep

def _slug(text: str, idx: int) -> str:
    clean = re.sub('[^a-zA-Z0-9]+', '-', text.lower()).strip('-')[:40]
    return clean or f'step-{idx}'

@dataclass
class PlanState:
    steps: list[PlanStep] = field(default_factory=list)

    @classmethod
    def from_architecture(cls, arch: dict) -> 'PlanState':
        steps = []
        idx = 1
        for repo_plan in arch.get('repo_plan', []) or []:
            for raw in repo_plan.get('steps', []) or []:
                steps.append(PlanStep(id=f'{idx}-{_slug(str(raw), idx)}', description=str(raw), repo=repo_plan.get('repo')))
                idx += 1
        for item in arch.get('files_to_inspect', []) or []:
            path = item.get('path', 'file')
            steps.append(PlanStep(id=f'{idx}-inspect-{_slug(path, idx)}', description=f'Inspect {path}', repo=item.get('repo'), target=path))
            idx += 1
        if not steps:
            steps = [PlanStep(id='1-inspect', description='Inspect relevant files'), PlanStep(id='2-implement', description='Implement changes'), PlanStep(id='3-test', description='Run tests')]
        return cls(steps)

    def mark_completed(self, ids: list[str]):
        done = set(ids or [])
        for step in self.steps:
            if step.id in done:
                step.status = 'done'

    def pending(self):
        return [step.model_dump() for step in self.steps if step.status != 'done']

    def to_dict(self):
        return {'steps': [s.model_dump() for s in self.steps], 'pending': self.pending()}
