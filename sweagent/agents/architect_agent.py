from sweagent.agents.base_agent import BaseAgent
from sweagent.schemas import ArchitectResponse

class ArchitectAgent(BaseAgent):

    def run(self, task, context, memory_summary):
        self.messages = [{'role': 'system', 'content': self.load_prompt('system_template') + '\nReturn ONLY valid JSON.'}, {'role': 'user', 'content': f"{self.load_prompt('instance_template')}\n\nTASK:\n{task}\n\nCONTEXT:\n{context}\n\nMEMORY:\n{memory_summary}"}]
        return self.validated_call(ArchitectResponse).model_dump()
