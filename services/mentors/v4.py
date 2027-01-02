"""Discussion on top of V3's artifact validators and Microsoft GroupChatBuilder."""
import re
import model
from v3 import Team, check, string

NAMES = {"guide":"导学导师","planner":"规划导师","tutor":"讲解导师","assessor":"测评导师",
         "diagnostician":"诊断导师","companion":"学伴","PLAN":"计划","TASK":"任务"}
PUBLIC = """同时给出 message（面向学生和同事的发言，60字内）。围绕具体学习内容，引用或质疑上一位的建议，给出有依据的调整，不重复职责、寒暄或汇报流程。首位说明要解决的具体问题。
可填 respond_to（discussion 中你回应的整数序号），handoff（从 pending 中选一个最需要接话的角色，没必要则留空）。不要编造其他人的发言。禁止出现内部编号、评分点、标准答案或未交付的承诺。"""
class Discussion(Team):
    def __init__(self, data, complete=model.complete, publish=None):
        super().__init__(data, self.generate)
        self.generate_json = complete
        self.publish = publish
        self.dialog = []
        self.calls_used = 0
        self.pending = []
        self.stage = None
        self.current = None
        self.allow = self.allow and not re.search(
            r"(?:不要|不需要|不想|不用|禁止|别|无需|不再)(?:再|新|做|安排|生成|布置|出){0,5}(?:题|练习|测验|测试|小测|习题|实操)",
            self.request["content"])
        if self.fixed and not self.single:
            # Fixed polling: every role in the experiment's predeclared order,
            # with no routing, skipping, handoff, revision or early reply.
            self.queue = (
                ["diagnostician","tutor","planner","audit","report","assessor","reply"]
                if self.answer else
                ["guide","clarity","planner","audit","tutor","assessor","reply"]
            )
            if not self.allow:
                self.queue = [stage for stage in self.queue if stage != "assessor"]

    def context(self, stage):
        ctx = super().context(stage)
        # Only short public utterances cross role boundaries. The rubric stays private.
        ctx["discussion"] = self.dialog[-4:]
        ctx["pending"] = list(self.pending)
        if stage == "route":
            ctx["pending"] = ["guide","planner","tutor"] + (["assessor"] if self.allow else [])
        material = ctx["material"]
        # Don't resend every old lesson, assignment or student event to each teacher.
        for kind,limit in (("LESSON",2),("REQUEST",2),("REPLY",2),("DIAGNOSIS",2),
                           ("REPORT",1),("QUIZ",3),("PRACTICAL",3)):
            for key in self.ids(kind)[:-limit]:
                material.pop(key,None)
        material.pop(self.event,None)
        if stage == "reply":
            # Compact the final summary; never include the generated exercise or grading key.
            for k,row in list(material.items()):
                if row["kind"] in ("INDEX","TASK","MASTERY"):
                    del material[k]
                else:
                    row["content"] = "" if row["kind"] in ("QUIZ","PRACTICAL") else row.get("content","")[:100]
        elif stage == "route":
            for k,row in list(material.items()):
                if row["kind"] == "SOURCE" and self.ids("CONCEPT"):
                    del material[k]
                elif row["kind"] in ("REQUEST","REPLY") and k not in self.ids("REQUEST","REPLY")[-4:]:
                    del material[k]
                elif row["kind"] == "LESSON":
                    row["content"] = row["content"][:180]
        if stage == "assessor":
            ctx["study_plan"] = [self.items[k]["title"] for k in self.ids("TASK")[-6:]]
        if stage == "planner":
            ctx["new_exercises"] = [self.items[k]["title"] for k in self.ids("QUIZ","PRACTICAL") if k.startswith("N")]
        if stage in ("planner","audit"):
            ctx["concept_index"] = {k:self.items[k]["title"] for k in self.ids("CONCEPT")[-8:]}
        if stage == "audit":
            ctx["task_minutes"] = {k:self.items[k]["minutes"] for k in material if self.items[k]["kind"]=="TASK"}
        if stage=="route" and self.ids("PLAN"):
            ctx["current_plan"] = self.items[self.ids("PLAN")[-1]].get("minutes")
        if stage=="clarity":
            ctx["concepts_to_review"] = [
                {"id":k,"title":self.items[k]["title"],"content":self.items[k]["content"],
                 "quote":self.items[k].get("quote","")}
                for k in self.ids("CONCEPT") if k.startswith("N")
            ]
            ctx["material"] = {}
        return ctx

    async def generate(self, prompt, ctx):
        check(self.calls_used < 12, "已达本轮调用上限")
        self.calls_used += 1
        if self.stage not in ("reply","diagnostician","review","audit","report","clarity") and not self.single:
            prompt += PUBLIC
        if self.stage == "route":
            prompt += "当学生要求多位导师讨论时，选择需要交付不同成果的角色。已有知识点可用时不重复提取。actions 按依赖和优先级排序。"
        if self.stage == "audit":
            prompt += "concept_index 为已提炼的知识点索引，并非独立资料。content 直接向规划师指出具体冲突或用一句话确认依据，不复述整份计划。"
        if self.stage=="planner":
            prompt += "用中文知识点名称，禁止在正文或任务中引用编号。至多4个任务，每个活动限35字。计划简述限60字。"
        if self.stage == "assessor":
            prompt += "message 只说练习目标，不透露解题思路或答案。只出一个短情境问题，题干限140字，rubric用100字内纯文本字符串，禁止嵌套、表格及代码。"
        if "retry" in ctx:
            prompt += "上一次未通过结构校验。缩短正文，输出完整有效JSON。不要在字符串内使用英文双引号。"
        prompt += "公开发言用中文角色名和知识点名称，不使用英文角色名或数字编号。reason限40字。"
        return await self.generate_json(prompt, ctx)

    def _advance(self, stage, obj):
        """Pick the next pending role when the queue is empty (v4 handoff)."""
        if self.fixed:
            return
        if not self.queue and not self.single and stage!="reply" and (stage!="route" or self.pending):
            suggested = obj.get("handoff")
            if self.pending:
                required = "guide" in self.pending and not self.ids("CONCEPT")
                choice = "guide" if required else suggested if suggested in self.pending else self.pending[0]
                self.pending.remove(choice)
                self.queue.append(choice)
            else:
                self.queue.append("reply")

    def _apply_clarity(self, role, obj):
        """Review readability without fixing a template; revise concepts in place before delivery."""
        verdict = obj.get("verdict")
        check(verdict in ("pass","revise"), "可读性结论必须是 pass 或 revise")
        reason = string(obj, "reason")
        content = string(obj, "content")
        rows = obj.get("concepts")
        new_ids = [k for k in self.ids("CONCEPT") if k.startswith("N")]
        check(new_ids, "没有可复核的知识点")
        updates = []
        if verdict == "revise":
            check(isinstance(rows, list) and rows, "revise 需给出 concepts 改写")
            for row in rows:
                check(isinstance(row, dict), "改写条目格式错误")
                kid = row.get("id")
                check(kid in new_ids, "改写条目编号无效")
                title = string(row, "title")
                body = string(row, "content")
                check(len(title) <= 256 and len(body) <= 20000, "改写内容过长")
                check(not any(kid == old for old, _, _ in updates), "重复改写条目")
                updates.append((kid, title, body))
        else:
            check(rows is None or isinstance(rows, list), "concepts 格式错误")
        for kid, title, body in updates:
            self.items[kid]["title"] = title
            self.items[kid]["content"] = body
        if updates:
            titles = "\n".join(self.items[k]["title"] for k in self.ids("CONCEPT"))
            for k in self.ids("INDEX"):
                if k.startswith("N"):
                    self.items[k]["content"] = titles
        review = content
        if updates:
            review += " 已改写：" + "、".join(self.items[kid]["title"] for kid, _, _ in updates)
        self.emit("REVIEW", role, "可读性检查", review[:2000], new_ids)
        self.current = dict(id=len(self.dialog)+1, role=role, message=content[:400],
                            respond_to=len(self.dialog) or None)
        self._advance("clarity", obj)
        return reason

    def public(self,text):
        def label(match):
            key=match.group()
            if key in NAMES:
                return NAMES[key]
            row=self.items.get(key,{})
            return {"SOURCE":"原课","REQUEST":"同学","ANSWER":"本次回答"}.get(row.get("kind"),row.get("title","课程资料"))
        return re.sub(r"(?<![a-zA-Z0-9])(?:[IN]\d+|"+"|".join(NAMES)+r")(?![a-zA-Z0-9])",label,text)

    def _needs_replan(self):
        """Condition changes must invalidate a stale plan, not just answer briefly."""
        plans = self.ids("PLAN")
        if not plans:
            return False
        plan = self.items[plans[-1]]
        if self.minutes is not None and plan.get("minutes") and self.minutes < plan["minutes"]:
            return True
        return bool(re.search(
            r"只剩|改成|改为|调整|重新安排|不要出题|不要练习|不要安排.{0,6}(?:题|计划)|只复习|只回顾|只做复习|取消.{0,6}(?:题|计划)",
            self.request["content"],
        ))

    def apply(self, stage, role, obj):
        check(isinstance(obj, dict), "需要一个对象")
        if stage == "clarity":
            return self._apply_clarity(role, obj)
        if stage == "route":
            actions = obj.get("actions")
            check(isinstance(actions,list) and all(isinstance(a,str) for a in actions),"actions 格式不正确")
            if not self.allow:
                actions = [a for a in actions if a!="assessor"]
            if not self.single and self._needs_replan():
                # Keep the model's useful choices, but force the condition change through planning.
                actions = ["planner"] + [a for a in actions if a != "planner"]
                if "tutor" not in actions:
                    actions.append("tutor")
            obj["actions"] = actions
        if stage == "assessor":
            check(self.allow,"本轮禁止出题")
        if stage=="planner":
            for row in [obj,*(obj.get("tasks") or [])]:
                for field in ("title","content"):
                    row[field]=self.public(string(row,field))
        reason = super().apply(stage,role,obj)
        if stage=="route" and self.queue and not self.fixed:
            # Follow the proposed priorities, except for missing prerequisites.
            self.pending = list(dict.fromkeys(obj["actions"]))
            if not self.ids("CONCEPT") and self.ids("SOURCE"):
                self.pending = ["guide"] + [a for a in self.pending if a!="guide"]
            self.queue.clear()
        elif stage=="diagnostician" and self.verdict=="difficulty" and not self.single and not self.fixed:
            self.pending = [a for a in self.queue if a!="reply"]
            self.queue.clear()
        if stage == "guide" and not self.single and not self.fixed:
            self.queue.insert(0, "clarity")

        # Mandatory verification and revision preempt ordinary handoffs.
        self._advance(stage, obj)
        if stage in ("audit","review","report","reply","diagnostician") or (stage=="route" and not self.queue):
            text = string(obj,"content")
        else:
            # The required public rationale is already generated by this speaker.
            # Losing an optional short message need not regenerate an entire lesson.
            text = (obj["message"].strip() if isinstance(obj.get("message"),str) else "") or reason
        target = obj.get("respond_to")
        if type(target) is not int or not 0 < target <= len(self.dialog):
            target = len(self.dialog) or None
        if len(text)>40 and text.endswith(("以","并","或","与","和","及","将","把")):
            text = text[:text.rfind("。")+1] or reason
        self.current = dict(id=len(self.dialog)+1, role=role, message=self.public(text)[:400], respond_to=target)
        return reason

    async def act(self, role):
        self.stage = self.queue[0]
        stage, _ = await super().act(role)
        call = self.log[-1]
        call.update(self.current)
        call["pending"] = self.pending.copy()
        self.dialog.append(self.current)
        if self.publish:
            self.publish(self.log)
        return stage,dict(status="active",content=self.current["message"])
