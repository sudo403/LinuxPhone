// Fixed GLES2 scene. Production builds have no entry point or EGL setup here.
#include <GLES2/gl2.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>

static int64_t now_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return -1;
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
static GLuint shader(GLenum kind, const char *src) {
    GLuint sh = glCreateShader(kind);
    glShaderSource(sh, 1, &src, NULL);
    glCompileShader(sh);
    GLint ok = 0;
    glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
    if (!ok) { glDeleteShader(sh); return 0; }
    return sh;
}
// Caller owns a fresh 256x256 pbuffer and a separate deadline watchdog.
int render392(int step,int (*permit)(void),int (*frame)(int64_t)) {
    int64_t t = now_ns();
    if (t < 0 || !permit || !permit()) return -1;
    GLuint vs = shader(GL_VERTEX_SHADER,
        "attribute vec2 pos; void main(){gl_Position=vec4(pos,0.,1.);}");
    GLuint fs = shader(GL_FRAGMENT_SHADER,
        "precision mediump float; uniform float k; void main(){vec2 p=gl_FragCoord.xy/256.;"
        "gl_FragColor=vec4(p.x,p.y,0.5+0.4*sin(12.*p.x+k),1.);}");
    GLuint program = glCreateProgram();
    int result = -2;
    if (!vs || !fs || !program) goto done;
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    glBindAttribLocation(program, 0, "pos");
    glLinkProgram(program);
    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (!ok) goto done;
    glUseProgram(program);
    glViewport(0, 0, 256, 256);
    GLfloat xy[] = {-1,-1, 3,-1, -1,3};
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, xy);
    glEnableVertexAttribArray(0);
    int count=0;
    int passes=step==3?32:step==2?8:1;
    if(step){glEnable(GL_BLEND);glBlendFunc(GL_CONSTANT_ALPHA,GL_ONE_MINUS_CONSTANT_ALPHA);
             glBlendColor(0,0,0,0.5f);}
    for (int i=0; i<(step?2048:60); ++i) {
        int64_t n = now_ns();
        if (n<t || n-t>=3000000000LL || !permit()) { result=-3; goto done; }
        if(step&&n-t>=450000000LL)break;
        for(int j=0;j<passes;j++){
        glUniform1f(glGetUniformLocation(program, "k"), (i+j)*0.1f);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        }
        glFinish();
        count++;
        int action=frame((now_ns()-n+999)/1000);
        if(!action){result=-3;goto done;}
        if(action==2&&step)break;
        if (glGetError()!=GL_NO_ERROR) goto done;
        if(!step)usleep(33333);
    }
    glDisable(GL_BLEND);
    GLubyte pixel[4];
    glReadPixels(128,128,1,1,GL_RGBA,GL_UNSIGNED_BYTE,pixel);
    if (glGetError()==GL_NO_ERROR && pixel[0]>=124 && pixel[0]<=132 &&
        pixel[1]>=124 && pixel[1]<=132 && now_ns()-t<(step?600000000LL:3000000000LL)) result=count;
done:
    glDisableVertexAttribArray(0);
    glUseProgram(0);
    glDeleteProgram(program);
    glDeleteShader(vs);
    glDeleteShader(fs);
    return result;
}
