from unittest import IsolatedAsyncioTestCase
import json
from v4 import Discussion
from test_v3 import SOURCE,CONCEPT,QUESTION,ANSWER,USER,GUIDE,PLAN,TUTOR,QUIZ,REPLY,OK,GRADE

CLARITY_PASS=dict(verdict="pass",content="可读性检查通过，保持原表达",concepts=[])
CLARITY_REVISE=dict(verdict="revise",content="已把长句改短并补一个例子",concepts=[
    dict(id="N1",title="平均速度：总路程除以总时间",content="**一句话**：平均速度=总路程÷总时间。\n- 例子：去程60km/h、回程40km/h，全程平均是48km/h，不是50。")])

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
        out=await self.simulate([SOURCE,USER],[dict(actions=["planner","guide","tutor"]),GUIDE,
            CLARITY_PASS,PLAN,dict(action="revise",content="删去没有出处的步骤"),PLAN,OK,TUTOR,REPLY])
        self.assertEqual(out["calls"][3]["withdrawn"],2)
        self.assertNotIn("outputs",out["calls"][3])
        self.assertIn("删去没有出处的步骤",self.ctx[5])
        self.assertEqual(sum(i["kind"]=="PLAN" for i in out["outputs"]),1)

    async def test_readability_revision(self):
        out=await self.simulate([SOURCE,USER],[dict(actions=["guide"]),GUIDE,CLARITY_REVISE,REPLY])
        self.assertEqual([c["stage"] for c in out["calls"]],["route","guide","clarity","reply"])
        concept=next(i for i in out["outputs"] if i["kind"]=="CONCEPT")
        self.assertEqual(concept["title"],"平均速度：总路程除以总时间")
        self.assertIn("例子",concept["content"])
        self.assertIn("总路程除以总时间",next(i for i in out["outputs"] if i["kind"]=="INDEX")["content"])
        self.assertTrue(any(i["kind"]=="REVIEW" for i in out["outputs"]))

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

    async def test_clarify_card_artifact(self):
        out=await self.simulate([SOURCE,CONCEPT,QUESTION,ANSWER],
            [dict(GRADE,verdict="ambiguous"),
             dict(TUTOR,action="clarify",title="需要补充信息",content="请说明你当时怎么理解题意。"),
             REPLY],rubric="私有细则")
        self.assertEqual([c["stage"] for c in out["calls"]],
                         ["diagnostician","review","reply"])
        self.assertEqual(out["calls"][0]["verdict"],"ambiguous")
        self.assertFalse(out["calls"][0]["hinted"])
        self.assertEqual(out["calls"][1]["action"],"clarify")
        self.assertIn("CLARIFY",[i["kind"] for i in out["outputs"]])
        clarify=next(i for i in out["outputs"] if i["kind"]=="CLARIFY")
        self.assertIn("请说明",clarify["content"])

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

    def test_clarification_context_is_explicit(self):
        card = dict(key="card",kind="CLARIFY",title="条件",content="请说明计算方法",refs=[])
        reply = dict(USER, refs=["card"], content="我用了平均数")
        def context(user):
            return Discussion(dict(items=[card,user],event=user["key"])).context("route")
        self.assertEqual(context(reply)["clarification"],
                         {"question":card["content"],"answer":reply["content"]})
        self.assertNotIn("clarification", context(USER))

    async def test_fixed_polling_order_and_no_routing(self):
        out=await self.simulate([SOURCE,USER],
            [GUIDE,CLARITY_PASS,PLAN,OK,TUTOR,QUIZ,REPLY],
            baseline=True,minutes=5)
        self.assertEqual([c["stage"] for c in out["calls"]],
                         ["guide","clarity","planner","audit","tutor","assessor","reply"])
        self.assertEqual([c["role"] for c in out["calls"]],
                         ["guide","tutor","planner","guide","tutor","assessor","companion"])
        self.assertFalse(any(c["stage"]=="route" for c in out["calls"]))

    async def test_decision_fields_are_recorded(self):
        out=await self.simulate([SOURCE,USER],
            [dict(actions=["guide","planner","tutor"]),GUIDE,CLARITY_PASS,PLAN,OK,TUTOR,REPLY],
            minutes=5)
        self.assertEqual(out["calls"][0]["actions"],["guide","planner","tutor"])
        self.assertEqual(out["calls"][2]["verdict"],"pass")
        self.assertEqual(out["calls"][4]["action"],"approve")

    async def test_fixed_polling_answer_does_not_branch_on_verdict(self):
        out=await self.simulate([SOURCE,CONCEPT,QUESTION,ANSWER],
            [dict(GRADE,verdict="difficulty"),TUTOR,PLAN,OK,
             dict(title="阶段",content="复习建议"),QUIZ,REPLY],
            baseline=True,rubric="私有细则")
        self.assertEqual([c["stage"] for c in out["calls"]],
                         ["diagnostician","tutor","planner","audit","report","assessor","reply"])
        self.assertEqual(out["status"],"waiting")

    async def test_condition_change_forces_replan(self):
        old_plan = dict(PLAN, kind="PLAN", key="old-plan", minutes=15, refs=["I2"])
        request = dict(USER, key="change", content="只剩4分钟，不要出题，只做复习")
        out = await self.simulate(
            [SOURCE, CONCEPT, old_plan, request],
            [dict(actions=[]), PLAN, OK, TUTOR, REPLY],
            minutes=4,
            allowTest=False,
        )
        self.assertEqual([c["stage"] for c in out["calls"]],
                         ["route", "planner", "audit", "tutor", "reply"])
        self.assertEqual(out["calls"][0]["actions"], ["planner", "tutor"])
        self.assertTrue(any(i["kind"] == "PLAN" and i["minutes"] == 3 for i in out["outputs"]))

    async def test_fixed_audit_revision_enters_summary(self):
        out = await self.simulate(
            [SOURCE, USER],
            [GUIDE, CLARITY_PASS, PLAN,
             dict(action="revise", content="缺少原始材料依据"), TUTOR, QUIZ, REPLY],
            baseline=True,
            minutes=5,
        )
        summary = json.loads(next(i for i in out["outputs"] if i["kind"] == "SUMMARY")["content"])
        self.assertTrue(any("缺少原始材料依据" in item for item in summary["unresolved"]))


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

    async def test_turn_requests_can_overlap(self):
        from unittest.mock import patch
        import asyncio, v3_api
        running = 0
        peak = 0
        class Probe:
            def __init__(self, payload, **kwargs):
                pass
            async def run(self):
                nonlocal running, peak
                running += 1
                peak = max(peak, running)
                await asyncio.sleep(0.05)
                running -= 1
                return {"ok": True}
        with patch.dict("os.environ", {"WORKSPACE_AGENT_TOKEN": "test"}), patch.object(v3_api, "Discussion", Probe):
            await asyncio.gather(
                v3_api.discuss({"ticket": "a"}, "test"),
                v3_api.discuss({"ticket": "b"}, "test"),
            )
        self.assertEqual(peak, 2)

    async def test_deadline_stops_before_next_model_call(self):
        from v3 import Team
        from test_v3 import SOURCE, USER
        async def fail(prompt, ctx):
            raise AssertionError("模型不应在超时后继续被调用")
        team = Team(dict(items=[SOURCE, USER], event="u"), fail)
        team.deadline = 0
        with self.assertRaises(TimeoutError):
            await team.run()
