package com.visionary.workspace;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.visionary.security.AuthContext;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

import static com.visionary.workspace.WorkspaceService.require;

/** Parsing is local. Client-supplied paths are never passed to the worker. */
@RestController
@RequestMapping("/api/materials")
public class MediaController {
    private static final org.slf4j.Logger log=org.slf4j.LoggerFactory.getLogger(MediaController.class);
    private final ObjectMapper json;
    private final Path module, root;
    private final String python;
    private final Semaphore capacity = new Semaphore(1);

    public MediaController(ObjectMapper json, @Value("${MATERIAL_MODULE:packages/materials}") String module,
            @Value("${MATERIAL_STORAGE:.runtime/materials}") String root,
            @Value("${MATERIAL_PYTHON:python}") String python) {
        this.json=json;
        this.module=Path.of(module).toAbsolutePath().normalize();
        this.root=Path.of(root).toAbsolutePath().normalize();
        this.python=python;
    }

    private Path userDir() {
        long user=AuthContext.currentRegisteredUserId().orElseThrow(
                ()->new ResponseStatusException(HttpStatus.UNAUTHORIZED));
        return root.resolve(Long.toString(user));
    }

    @PostMapping("/parse")
    public ObjectNode parse(@RequestParam("file") MultipartFile file,
            @RequestParam(defaultValue="local") String provider,
            @RequestParam(defaultValue="") String visionKey,
            @RequestParam(defaultValue="false") boolean fullPdf) throws IOException, InterruptedException {
        Path dir=userDir();
        require(Set.of("local","zhipu","qwen").contains(provider),"视觉模型不支持");
        if(!provider.equals("local")) require(visionKey.matches("[!-~]{1,512}"),"请检查视觉 API Key");
        long started=System.nanoTime();
        String name=Objects.toString(file.getOriginalFilename(),"");
        String ext=name.substring(name.lastIndexOf('.')+1).toLowerCase(Locale.ROOT);
        require(!file.isEmpty() && name.length()<=200 && Set.of("ppt","pptx","pdf","mp4",
            "jpg","jpeg","png","webp","bmp","tif","tiff").contains(ext),"文件为空或格式不支持");
        if(!capacity.tryAcquire()) throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS,"解析器忙，请稍后重试");
        log.info("parse start type={} bytes={} vision={} fullPdf={}",ext,file.getSize(),provider,fullPdf);
        try {
            Files.createDirectories(dir);
            Path job=Files.createTempDirectory(dir,"job-");
            Path input=job.resolve("source."+ext),result=job.resolve("parsed.json");
            try {
                file.transferTo(input);
                ProcessBuilder pb=new ProcessBuilder(python,"-B","-m","multimodal_plugin.workspace",
                        input.toString(),dir.toString(),result.toString(),"--config-stdin").directory(module.toFile());
                pb.environment().keySet().removeIf(k->k.matches("(?i).*(PASSWORD|TOKEN|SECRET|API_KEY).*"));
                pb.redirectOutput(ProcessBuilder.Redirect.DISCARD).redirectError(ProcessBuilder.Redirect.INHERIT);
                Process task=pb.start();
                try {
                    try(var stream=task.getOutputStream()) {
                        json.writeValue(stream,Map.of("provider",provider,"fullPdf",fullPdf,
                                "key",provider.equals("local")?"":visionKey));
                    }
                    if(!task.waitFor(9,TimeUnit.MINUTES)) throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT,"解析超时，请缩短视频");
                    require(task.exitValue()==0 && Files.isRegularFile(result),"未能解析材料，请检查格式、识别依赖和模型目录");
                } finally {
                    if(task.isAlive()) task.destroyForcibly().waitFor();
                }
                ObjectNode payload=(ObjectNode)json.readTree(result.toFile());
                String hash=payload.path("content_sha256").asText();
                require(hash.matches("[0-9a-f]{64}"),"缺少材料摘要");
                if(ext.equals("mp4")) Files.move(input,dir.resolve(hash+".mp4"),StandardCopyOption.REPLACE_EXISTING);
                log.info("parse result segments={} issues={}",payload.path("segments").size(),payload.path("issues").size());
                for (var segment:payload.path("segments")) {
                    if (segment instanceof ObjectNode row && "asr".equals(row.path("method").asText()))
                        row.put("text",MaterialImport.speechText("asr",row.path("text").asText()));
                }
                return payload.put("filename",name);
            } finally {
                Files.deleteIfExists(input);
                Files.deleteIfExists(result);
                Files.deleteIfExists(job);
            }
        } finally {
            log.info("parse end type={} elapsedMs={}",ext,(System.nanoTime()-started)/1_000_000);
            capacity.release();
        }
    }

    @GetMapping("/assets/{asset}")
    public ResponseEntity<FileSystemResource> asset(@PathVariable String asset) {
        Path dir=userDir();
        require(asset.matches("[0-9a-f]{64}[.](png|mp4)"),"无效资源名");
        boolean video=asset.endsWith(".mp4");
        Path path=(video?dir:dir.resolve("images")).resolve(asset);
        if(!Files.isRegularFile(path)) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
            .contentType(video?MediaType.valueOf("video/mp4"):MediaType.IMAGE_PNG)
            .body(new FileSystemResource(path));
    }
}
