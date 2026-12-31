package com.visionary.workspace;

import com.visionary.security.AuthContext;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/learning-sessions/{session}/workspace/turns")
public class WorkspaceTurnController {
    private final WorkspaceTurns turns;

    @GetMapping("/{event}/progress")
    public Object progress(@PathVariable long session,@PathVariable String event) {
        return turns.progress(user(),session,event,false);
    }

    @PostMapping("/{event}/stop")
    public Object stop(@PathVariable long session,@PathVariable String event) {
        return turns.progress(user(),session,event,true);
    }

    private long user() {
        return AuthContext.currentRegisteredUserId()
                .orElseThrow(()->new ResponseStatusException(HttpStatus.UNAUTHORIZED));
    }

    @PostMapping("/{event}")
    public WorkspaceTurns.Result run(@PathVariable long session,@PathVariable String event,
                                     @RequestBody WorkspaceTurns.Options options) {
        long user=AuthContext.currentRegisteredUserId()
                .orElseThrow(()->new ResponseStatusException(HttpStatus.UNAUTHORIZED));
        return turns.run(user,session,event,options);
    }
}
