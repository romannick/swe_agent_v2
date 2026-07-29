from sweagent.agents.base_agent import BaseAgent
from sweagent.schemas import ReviewerResponse

class ReviewerAgent(BaseAgent):

    def run(self, task, diffs, impact, memory_summary):
        self.messages = [{'role': 'system', 'content': self.load_prompt('system_template') + '\nReturn ONLY valid JSON.'}, {'role': 'user', 'content': f"{self.load_prompt('instance_template')}\nTASK:{task}\nMEMORY:{memory_summary}\nIMPACT:{self.compact(impact)}\nDIFFS:{self.compact(diffs, 32000)}"}]
        return self.validated_call(ReviewerResponse).model_dump()
