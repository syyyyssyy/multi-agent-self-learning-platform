import json
from unittest import IsolatedAsyncioTestCase

from v3 import Team

SOURCE=dict(key="src",kind="SOURCE",content="总路程除以总时间",title="课件")
CONCEPT=dict(key="point",kind="CONCEPT",content="定义",title="速度",refs=["src"])
QUESTION=dict(key="q",kind="QUIZ",content="测速",refs=["point"])
USER=dict(key="u",kind="REQUEST",content="学习")
ANSWER=dict(key="a",kind="ANSWER",refs=["q"],content="学生原答",hinted=False)
GUIDE=dict(concepts=[dict(title="速度",content="定义",quote="总路程",source="I1")])
PLAN=dict(title="安排",content="复习",tasks=[dict(title="阅读",content="学习原文",minutes=3)])
TUTOR=dict(title="理解",content="示范答案")
QUIZ=dict(title="独立验证",content="新的任务",kind="QUIZ",rubric="教师评分点",concept="I2")
REPLY=dict(content="简短回答")
OK=dict(content="原课支持",action="approve")
GRADE=dict(title="诊断",content="可观察证据",mastery="不确定性")


class TestV3(IsolatedAsyncioTestCase):
    async def execute(self,items,steps,**options):
        self.contexts=[]
        replies=iter(steps)
        async def fake(prompt,ctx):
            self.contexts.append(json.dumps(ctx,ensure_ascii=False))
            return json.dumps(dict(reason="测试",**next(replies))),dict(input=1,output=2)
        return await Team(dict(items=items,event=items[-1]["key"],**options),fake).run()

    async def test_full(self):
        result=await self.execute([SOURCE,USER],[dict(actions=["guide","planner","tutor","assessor"]),
            GUIDE,PLAN,OK,TUTOR,QUIZ,REPLY],minutes=5)
        self.assertEqual([e["kind"] for e in result["outputs"]],["CONCEPT","INDEX","PLAN","TASK","REVIEW","LESSON","QUIZ","REPLY","SUMMARY"])
        self.assertNotIn("示范答案",self.contexts[5])
        self.assertNotIn("教师评分点",self.contexts[6])
        self.assertEqual(result["status"],"waiting")

    async def test_pass_and_difficulty(self):
        for verdict,steps,expected in [
            ("passed",[dict(title="阶段",content="复习建议")],["diagnostician","report","reply"]),
            ("difficulty",[TUTOR,PLAN,OK,QUIZ],["diagnostician","tutor","planner","audit","assessor","reply"]),
            ("ambiguous",[dict(TUTOR,action="probe"),QUIZ],["diagnostician","review","assessor","reply"]),
            ("ambiguous",[dict(TUTOR,action="clarify")],["diagnostician","review","reply"])]:
            result=await self.execute([SOURCE,CONCEPT,QUESTION,ANSWER],
                [dict(GRADE,verdict=verdict),*steps,REPLY],rubric="私有标准")
            self.assertEqual([c["stage"] for c in result["calls"]],expected)
            self.assertIn("私有标准",self.contexts[0])
            for call,ctx in zip(result["calls"][1:],self.contexts[1:]):
                self.assertNotIn("私有标准",ctx)
                if call["stage"] in ("planner","tutor","report","audit"):
                    self.assertIn("学生原答",ctx)
                else:
                    self.assertNotIn("学生原答",ctx)
            self.assertIn("point",result["outputs"][1]["refs"])

    async def test_six_independent_roles(self):
        for role,response,kind in [
            ("guide",GUIDE,"CONCEPT"),("tutor",TUTOR,"LESSON"),("assessor",QUIZ,"QUIZ"),
            ("companion",dict(REPLY,actions=[]),"REPLY"),("planner",PLAN,"PLAN"),
            ("diagnostician",dict(GRADE,verdict="difficulty"),"DIAGNOSIS")]:
            with self.subTest(role=role):
                items=[SOURCE,CONCEPT,QUESTION,ANSWER] if role=="diagnostician" else [SOURCE,CONCEPT,USER]
                r=await self.execute(items,[response],role=role,rubric="测试")
                self.assertEqual([c["role"] for c in r["calls"]],[role])
                self.assertIn(kind,[o["kind"] for o in r["outputs"]])

    async def test_transport_requires_internal_token(self):
        from unittest.mock import patch
        import v3_api
        with patch.dict("os.environ",{"WORKSPACE_AGENT_TOKEN":"private-test"}):
            with self.assertRaises(v3_api.HTTPException) as failure:
                await v3_api.turn({},"wrong")
            self.assertEqual(failure.exception.status_code,401)

    async def test_direct_and_single(self):
        direct=await self.execute([SOURCE,USER],[dict(REPLY,actions=[])])
        self.assertEqual([e["kind"] for e in direct["outputs"]],["REPLY","SUMMARY"])
        standalone=await self.execute([SOURCE,USER],[TUTOR],role="tutor")
        self.assertEqual([e["kind"] for e in standalone["outputs"]],["LESSON"])

    async def test_replan_without_test(self):
        old=dict(key="p",kind="PLAN",title="原计划",content="旧内容")
        result=await self.execute([SOURCE,CONCEPT,old,USER],
            [dict(actions=["planner","assessor"]),PLAN,OK,REPLY],allowTest=False,minutes=4)
        self.assertEqual(result["outputs"][0]["replaces"],"p")
        self.assertNotIn("QUIZ",[i["kind"] for i in result["outputs"]])

    async def test_review_discards_bad_draft_and_rechecks(self):
        correction=dict(action="revise",content="证据不符")
        steps=[dict(actions=["planner"]),dict(PLAN,title="错误草案"),correction,PLAN,OK,REPLY]
        result=await self.execute([SOURCE,CONCEPT,USER],steps)
        self.assertEqual(result["calls"][1]["withdrawn"],2)
        self.assertIn("证据不符",self.contexts[3])
        self.assertNotIn("错误草案",str(result["outputs"]))
        with self.assertRaises(ValueError):
            await self.execute([SOURCE,CONCEPT,USER],[*steps[:4],correction,correction])

    async def test_source_scoped_excerpts(self):
        src=dict(SOURCE,content="第一句。\n第二句！")
        row=dict(title="知识点",content="讲解",source="I1",quote_id="Q2")
        bad=dict(concepts=[dict(row,quote_id="Q3")])
        result=await self.execute([src,USER],[bad,dict(concepts=[row])],role="guide")
        self.assertIn("error",result["calls"][0])
        self.assertEqual(result["outputs"][0]["quote"],"第二句！")
        self.assertIn("Q2",self.contexts[0])

    async def test_reject_and_retry(self):
        bad=dict(concepts=[*GUIDE["concepts"],dict(GUIDE["concepts"][0],quote="伪造")])
        result=await self.execute([SOURCE,USER],[bad,GUIDE],role="guide")
        self.assertEqual(len(result["outputs"]),2)
        self.assertIn("error",result["calls"][0])
        with self.assertRaises(ValueError):
            await self.execute([SOURCE,USER],[PLAN,PLAN],role="planner",minutes=2)

    async def test_hints_block_pass(self):
        with self.assertRaises(ValueError):
            await self.execute([SOURCE,CONCEPT,QUESTION,dict(ANSWER,hinted=True)],
                               [dict(GRADE,verdict="passed")]*2,rubric="参考解")
