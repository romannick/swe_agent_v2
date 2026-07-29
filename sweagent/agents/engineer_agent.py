from sweagent.agents.base_agent import BaseAgent
from sweagent.schemas import EngineerResponse

class EngineerAgent(BaseAgent):

    def run(self, task, architecture, context, memory, tools, plan_state):
        self.messages = [{'role': 'system', 'content': self.load_prompt('system_template') + '\nReturn ONLY valid JSON.'}, {'role': 'user', 'content': f"{self.load_prompt('instance_template')}\nTASK:{task}\nARCHITECTURE:{self.compact(architecture)}\nPLAN:{self.compact(plan_state.to_dict())}\nCONTEXT:{context}\nTOOLS:{tools.describe()}\nMEMORY:{memory.summary_text()}"}]
        return self._loop(memory, tools, plan_state)

    def repair(self, task, test_output, memory, tools, plan_state):
        self.messages.append({'role': 'user', 'content': 'Tests failed. Repair using tools. Failure output:\n' + test_output[:30000] + '\nPLAN:' + self.compact(plan_state.to_dict())})
        return self._loop(memory, tools, plan_state, steps=max(2, self.max_steps // 2))

    def _loop(self, memory, tools, plan_state, steps=None):
        final = {'status': 'started'}
        for _ in range(steps or self.max_steps):
            resp = self.validated_call(EngineerResponse)
            data = resp.model_dump()
            plan_state.mark_completed(resp.completed_steps)
            if resp.status in {'done', 'complete'} and (not resp.actions):
                return data
            if not resp.actions:
                self.messages.append({'role': 'user', 'content': 'No actions returned. Call tools or return status=done.'})
                continue
            results = []
            for action in resp.actions:
                res = tools.run(action.tool, action.args)
                payload = {'tool': action.tool, 'args': action.args, 'ok': res.ok, 'output': res.output, 'error': res.error}
                results.append(payload)
                memory.add_tool_result(action.tool, action.args, res.output if res.ok else res.error)
                if action.tool in {'write_file', 'replace_text', 'apply_patch'} and res.ok:
                    memory.add_modified_file(action.args.get('repo') or 'primary', action.args.get('path', '<patch>'))
            self.messages.append({'role': 'assistant', 'content': self.compact(data)})
            self.messages.append({'role': 'user', 'content': 'Tool results:\n' + self.compact(results) + '\nUpdated plan:\n' + self.compact(plan_state.to_dict())})
            final = data
        return final
