from unittest import IsolatedAsyncioTestCase
import json
from v4 import Discussion
from test_v3 import SOURCE,CONCEPT,QUESTION,ANSWER,USER,GUIDE,PLAN,TUTOR,QUIZ,REPLY,OK,GRADE

class DiscussionTests(IsolatedAsyncioTestCase):
    async def simulate(self,items,responses,**opts):
        self.ctx=[]
        self.events=[]
        async def fake(prompt,ctx):
            self.ctx.append(json.dumps(ctx,ensure_ascii=False))
            obj=responses.pop(0)
            return json.dumps(dict(reason="依据",message="公开建议",**obj)),dict(input=5,output=2)
        data=dict(items=items,event=items[-1]["key"],**opts)
        result=await Discussion(data, fake, lambda calls:self.events.append(len(calls))).run()
        self.assertFalse(responses)
        return result

    async def test_handoff_changes_order(self):
        for who in ("assessor","tutor"):
            steps=[QUIZ,TUTOR] if who=="assessor" else [TUTOR,QUIZ]
            out=await self.simulate([SOURCE,CONCEPT,USER],[dict(actions=["tutor","assessor"],handoff=who),*steps,REPLY])
            self.assertEqual(out["calls"][1]["role"],who)
            self.assertIn("公开建议",self.ctx[2])
            self.assertNotIn("教师评分点","".join(self.ctx))
            self.assertEqual(self.events,[1,2,3,4])
            self.assertEqual(out["calls"][2]["respond_to"],2)

    async def test_revision(self):
        out=await self.simulate([SOURCE,USER],[dict(actions=["planner","guide","tutor"]),GUIDE,PLAN,
            dict(action="revise",content="删去没有出处的步骤"),PLAN,OK,TUTOR,REPLY])
        self.assertEqual(out["calls"][2]["withdrawn"],2)
        self.assertNotIn("outputs",out["calls"][2])
        self.assertIn("删去没有出处的步骤",self.ctx[4])
        self.assertEqual(sum(i["kind"]=="PLAN" for i in out["outputs"]),1)

    async def test_single_and_short(self):
        for opts,steps in [({"role":"tutor"},[TUTOR]),({},[dict(actions=[],content="直接答复")])]:
            result=await self.simulate([SOURCE,CONCEPT,USER],steps,**opts)
            self.assertEqual(len(result["calls"]),1)

    async def test_no_quiz(self):
        result=await self.simulate([SOURCE,CONCEPT,dict(USER,content="不要练习")],
            [dict(actions=["assessor","planner"],handoff="assessor"),PLAN,OK,REPLY])
        self.assertNotIn("assessor",[c["role"] for c in result["calls"]])

    async def test_answer(self):
        await self.simulate([SOURCE,CONCEPT,QUESTION,ANSWER],
            [dict(GRADE,verdict="difficulty"),TUTOR,PLAN,OK,QUIZ,REPLY],rubric="私有细则")
        self.assertNotIn("私有细则","".join(self.ctx[1:]))

    async def test_no_regeneration_for_optional_message(self):
        calls=0
        steps=iter([dict(actions=["tutor"]),TUTOR,REPLY])
        async def fake(prompt,ctx):
            nonlocal calls
            calls+=1
            return json.dumps(dict(reason="依据选型条件",**next(steps))),{}
        result=await Discussion(dict(items=[SOURCE,CONCEPT,USER],event="u"),fake).run()
        self.assertEqual(calls,3)
        self.assertEqual(result["calls"][1]["message"],"依据选型条件")


class ModelScopeTests(IsolatedAsyncioTestCase):
    async def test_private_settings_removed_before_dispatch_and_reset_on_failure(self):
        from unittest.mock import patch
        import asyncio, model, v3_api
        from fastapi import HTTPException
        observed = []
        class Probe:
            def __init__(self, payload, **kwargs):
                observed.append(set(payload))
            async def run(self):
                observed.append(await asyncio.to_thread(model.settings))
                raise ValueError("test failure")
        with patch.dict("os.environ", {"WORKSPACE_AGENT_TOKEN": "test"}), patch.object(v3_api, "Discussion", Probe):
            with self.assertRaises(HTTPException):
                await v3_api.discuss({"ticket":"t", "generation":{"provider":"qwen-plus","key":"test-key"}}, "test")
        self.assertEqual(observed, [{"ticket"}, (model.PROVIDERS["qwen-plus"],"qwen-plus","test-key")])
        self.assertIsNone(model.generation.get())
