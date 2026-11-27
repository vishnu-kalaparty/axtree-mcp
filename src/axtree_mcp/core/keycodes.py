"""The key names the input layer accepts and the codes they produce, on a US layout. Here, apart
from any system, so the rules for what a key does can be checked against every name."""

RETURN = (36, 76)  # return, enter
DELETE = (51, 117)  # delete (backspace), forward delete
SPACE = (49,)

CODES = {
    k: int(v)
    for k, v in (
        pair.rsplit(":", 1)
        for pair in (
            "a:0 s:1 d:2 f:3 h:4 g:5 z:6 x:7 c:8 v:9 b:11 q:12 w:13 e:14 r:15 y:16 t:17 1:18 2:19 "
            "3:20 4:21 6:22 5:23 =:24 9:25 7:26 -:27 8:28 0:29 ]:30 o:31 u:32 [:33 i:34 p:35 "
            "return:36 l:37 j:38 ':39 k:40 ;:41 \\:42 ,:43 /:44 n:45 m:46 .:47 tab:48 space:49 "
            "`:50 delete:51 backspace:51 escape:53 enter:76 forwarddelete:117 home:115 end:119 "
            "pageup:116 pagedown:121 left:123 right:124 down:125 up:126"
        ).split()
    )
}
