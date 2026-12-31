package com.visionary.workspace;

import com.visionary.security.AuthContext;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import java.util.List;
import static com.visionary.workspace.Workspace.*;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/learning-sessions/{session}/workspace")
public class WorkspaceController {
    private final WorkspaceService service;

    private long user() {
        return AuthContext.currentRegisteredUserId()
                .orElseThrow(()->new ResponseStatusException(HttpStatus.UNAUTHORIZED));
    }

    @GetMapping
    public List<Entry> list(@PathVariable long session, @RequestParam(required=false) Section section,
                            @RequestParam(defaultValue="false") boolean history) {
        return service.list(user(),session,section,history);
    }

    @GetMapping("/{key}/trace")
    public List<Entry> trace(@PathVariable long session,@PathVariable String key) {
        return service.trace(user(),session,key);
    }

    @PostMapping("/materials")
    public List<Entry> materials(@PathVariable long session,@RequestBody MaterialImport input) {
        return service.importMaterial(user(),session,input);
    }

    public record Review(String text) {}
    @PostMapping("/materials/{key}/review")
    public Entry review(@PathVariable long session,@PathVariable String key,@RequestBody Review input) {
        return service.review(user(),session,key,input.text());
    }

    @PostMapping("/submissions")
    public Entry submit(@PathVariable long session,@RequestBody Submission input) {
        boolean answer=input.exercise()!=null;
        boolean supplement=input.clarification()!=null;
        WorkspaceService.require(!(answer && supplement),"补充信息与答题请分开提交");
        Item item=new Item(input.key(),answer?Kind.ANSWER:Kind.REQUEST,Role.STUDENT,
                answer?"学生作答":supplement?"补充信息":"学习请求",input.text(),
                answer?List.of(input.exercise()):supplement?List.of(input.clarification()):List.of(),
                input.replaces(),null,null,input.hinted(),null);
        return service.publish(user(),session,item,null);
    }
}
