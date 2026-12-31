using System;
using System.IO;
using System.Diagnostics;
using System.Reflection;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.IO.Compression;
using System.Text;
using System.Threading.Tasks;
using System.Linq;
[assembly: AssemblyTitle("DeepSeek Harness 安装程序")]
[assembly: AssemblyProduct("DeepSeek Harness")]
[assembly: AssemblyVersion("0.1.7.0")]
internal static class Setup {
    const string Version="0.1.7";
    static readonly string Self=Assembly.GetExecutingAssembly().Location;
    static string Product,Desktop,Menu;
    static string Hex(byte[] d){return BitConverter.ToString(d).Replace("-","").ToLowerInvariant();}
    static string Hash(string f){using(var sha=SHA256.Create())using(var s=File.OpenRead(f))return Hex(sha.ComputeHash(s));}
    static string Options,Projects,Previous;
    const string Stamp="DSH Film projects v1";
    static readonly UTF8Encoding Utf8=new UTF8Encoding(false);
    static readonly string Local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    static bool Eq(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static bool Under(string a,string b){return Eq(a,b)||a.StartsWith(b+"\\",StringComparison.OrdinalIgnoreCase);}
    static string Check(string raw){
        string p=raw.Trim();
        if(!System.Text.RegularExpressions.Regex.IsMatch(p,@"^[A-Za-z]:\\[^\\]")||p.IndexOfAny(Path.GetInvalidPathChars())>=0||p.Substring(2).IndexOf(':')>=0)
            throw new IOException("请选择本机磁盘下的专用文件夹。");
        p=Path.GetFullPath(p).TrimEnd('\\');
        if(p.Length<4||p.Length>115||new DriveInfo(Path.GetPathRoot(p)).DriveType!=DriveType.Fixed)
            throw new IOException("请选择较短的本机固定磁盘目录，不能使用盘符根目录。");
        for(var d=new DirectoryInfo(p);d!=null;d=d.Parent)
            if(d.Exists&&(d.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("不支持链接或重定向目录："+d.FullName);
        if(Under(p,Environment.GetFolderPath(Environment.SpecialFolder.Windows)))throw new IOException("不能选择系统目录。");
        return p;
    }
    static void Validate(){
        Product=Check(Product);Projects=Check(Projects);
        if(Under(Projects,Product)||Under(Product,Projects))throw new IOException("软件与项目资料目录必须分开，不能相互包含。");
        string marker=Path.Combine(Projects,".dsh-film-library");
        if(Directory.Exists(Projects)&&Directory.EnumerateFileSystemEntries(Projects).Any()&&
            (!File.Exists(marker)||(File.GetAttributes(marker)&FileAttributes.ReparsePoint)!=0||File.ReadAllText(marker).Trim()!=Stamp))
            throw new IOException("项目资料目录须为空或为已有的 DSH 资料库。请新建子文件夹，原目录不会被覆盖。");
    }
    static bool Mine(string target,string exe){
        if(Eq(target,exe))return true;
        if(Previous!=null&&Eq(target,Previous))return true;
        foreach(string root in new[]{"ZhiYing","ZhiYingFilm","DSH Film"})
          foreach(string v in new[]{"0.1.3","0.1.4","0.1.5","0.1.6",Version})
            if(Eq(target,Path.Combine(Local,"Programs",root,v,"DeepSeekHarness.exe")))return true;
        return false;
    }
    static void Link(string file,string exe,bool check){
        dynamic o=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic l=o.CreateShortcut(file);
        if(File.Exists(file)&&!Mine((string)l.TargetPath,exe))throw new IOException("同名快捷方式指向其他应用，请先重命名："+file);
        if(check)return;
        l.TargetPath=exe;l.Description="DeepSeek Harness · Film（本地集成版）";l.Arguments="";
        l.WorkingDirectory=Path.GetDirectoryName(exe);l.IconLocation=exe+",0";l.Save();
    }
    static void Save(string file,string value){
        var tmp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
        File.WriteAllText(tmp,value,Utf8);
        if(File.Exists(file))File.Replace(tmp,file,null);else File.Move(tmp,file);
    }
    static TextBox Row(Form f,string label,string value,int y){
        f.Controls.Add(new Label{Text=label,Left=26,Top=y,Width=590,Height=24});
        var field=new TextBox{Left=26,Top=y+28,Width=480,Text=value};
        var pick=new Button{Text="浏览…",Left=516,Top=y+26,Width=86,Height=31};
        pick.Click+=(o,e)=>{using(var d=new FolderBrowserDialog{Description=label,ShowNewFolderButton=true,SelectedPath=field.Text}){
            if(d.ShowDialog(f)==DialogResult.OK)field.Text=d.SelectedPath;}};
        f.Controls.Add(field);f.Controls.Add(pick);return field;
    }
    static bool Choose(){
        using(var form=new Form{Text="DeepSeek Harness · 安装设置",ClientSize=new System.Drawing.Size(630,435),
          Font=new System.Drawing.Font("Microsoft YaHei UI",10),AutoScaleMode=AutoScaleMode.Dpi,
          StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false}){
          form.Controls.Add(new Label{Text="安装 DeepSeek Harness  ·  Film "+Version+"  本地集成版",Left=26,Top=20,Width=600,Height=28,Font=new System.Drawing.Font("Microsoft YaHei UI",13,System.Drawing.FontStyle.Bold)});
          var appdir=Row(form,"软件安装目录（将创建 "+Version+" 版本子目录）",Product,68);
          var projects=Row(form,"项目资料目录（选择空目录或已有 DSH 资料库）",Projects,151);
          form.Controls.Add(new Label{Text="此目录保存原件副本、分镜、配音、素材、动画工程及成片。\\n首次启动会复制旧工作区中缺少的项目，保留原件，不覆盖同名项目。\\n运行环境与临时缓存仍在 WSL Ubuntu 内，需预留约 7 GB 空间。\\n安装前请结束制作并退出旧版。安装后按 Ctrl+Shift+O 打开资料目录。".Replace("\\n","\n"),Left=26,Top=230,Width=585,Height=120});
          var go=new Button{Text="安装",Left=496,Top=369,Width=106,Height=37};
          var cancel=new Button{Text="取消",Left=376,Top=369,Width=104,Height=37,DialogResult=DialogResult.Cancel};
          go.Click+=(o,e)=>{try{Product=appdir.Text;Projects=projects.Text;Validate();form.DialogResult=DialogResult.OK;}
            catch(Exception x){MessageBox.Show(form,x.Message,"请检查目录");}};
          form.Controls.Add(go);form.Controls.Add(cancel);form.AcceptButton=go;form.CancelButton=cancel;
          return form.ShowDialog()==DialogResult.OK;
        }
    }
    static void Install(){
        Validate();
        string dir=Path.Combine(Product,Version);
        string exe=Path.Combine(dir,"DeepSeekHarness.exe");
        Check(dir);
        Link(Path.Combine(Desktop,"DSH.lnk"),exe,true);
        Link(Path.Combine(Menu,"DSH.lnk"),exe,true);
        Directory.CreateDirectory(Product);
        Directory.CreateDirectory(Projects);
        Validate();
        var marker=Path.Combine(Projects,".dsh-film-library");
        if(!File.Exists(marker))using(var f=new StreamWriter(new FileStream(marker,FileMode.CreateNew,FileAccess.Write),Utf8)){f.Write(Stamp);}

        string tmp=Path.Combine(Product,".install-"+Guid.NewGuid().ToString("N"));
        string payload=tmp+".zip";
        try{
           using(var f=File.OpenRead(Self))using(var rdr=new BinaryReader(f)){
              long len=f.Length;
              f.Position=len-40;
              long size=rdr.ReadInt64();byte[] expected=rdr.ReadBytes(32);
              if(size<1||size>len-40)throw new InvalidDataException("安装包长度错误。");
              f.Position=len-40-size;
              using(var dst=new FileStream(payload,FileMode.CreateNew,FileAccess.Write)){
                byte[] buf=new byte[1048576];int count;
                while(size>0&&(count=f.Read(buf,0,(int)Math.Min(size,buf.Length)))>0){dst.Write(buf,0,count);size-=count;}
              }
              if(Hash(payload)!=Hex(expected))throw new InvalidDataException("安装包校验失败。");
           }
           Directory.CreateDirectory(tmp);
           ZipFile.ExtractToDirectory(payload,tmp,Encoding.UTF8);
           string fileList=Path.Combine(tmp,"install.sha256");
           if(!File.Exists(fileList)||!File.Exists(Path.Combine(tmp,"DeepSeekHarness.exe")))throw new InvalidDataException("找不到安装清单。");
           string target=Directory.Exists(dir)?dir:tmp;
           foreach(string row in File.ReadLines(fileList)){
              string file=Path.Combine(target,row.Substring(66));
              if(!File.Exists(file)||Hash(file)!=row.Substring(0,64))throw new InvalidDataException("安装目录已更改或校验失败，请保留原文件后重试。");
           }
           if(target==tmp)Directory.Move(tmp,dir);
           Save(Path.Combine(dir,"resources","film-library.txt"),Projects);
           Directory.CreateDirectory(Desktop);Directory.CreateDirectory(Menu);
           Link(Path.Combine(Desktop,"DSH.lnk"),exe,false);
           Link(Path.Combine(Menu,"DSH.lnk"),exe,false);
           Directory.CreateDirectory(Path.GetDirectoryName(Options));
           Save(Options,Product+"\n"+Projects+"\n"+exe);
        }finally{
            if(File.Exists(payload))File.Delete(payload);
            if(Directory.Exists(tmp)&&Path.GetDirectoryName(Path.GetFullPath(tmp))==Path.GetFullPath(Product)&&Path.GetFileName(tmp).StartsWith(".install-"))Directory.Delete(tmp,true);
        }
    }
    [STAThread] static int Main(string[] args){
        Application.EnableVisualStyles();
        bool silent=args.Contains("--silent"),test=args.Contains("--test");
        Product=Path.Combine(Local,"Programs","DSH Film");
        Projects=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),"DSH","Projects");
        Options=Path.Combine(Local,"DSH-Film","locations.txt");
        Desktop=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        Menu=Environment.GetFolderPath(Environment.SpecialFolder.Programs);
        if(test){
           string parent=Path.Combine(Path.GetDirectoryName(Self),"install-check");
           Product=Path.Combine(parent,"软件 安装");Projects=Path.Combine(parent,"我的 视频资料");Options=Path.Combine(parent,"locations.txt");Desktop=Path.Combine(parent,"Desktop");Menu=Path.Combine(parent,"Menu");
        }
        if(File.Exists(Options)){
            var lines=File.ReadAllLines(Options);
            if(lines.Length==3){Product=lines[0];Projects=lines[1];Previous=lines[2];}
        }
        if(silent||test){
            try{Install();return 0;}catch(Exception e){File.WriteAllText(test?Path.Combine(Path.GetDirectoryName(Self),"setup-test-error.txt"):Path.Combine(Path.GetTempPath(),"DSH-Film-setup-error.txt"),e.ToString());return 1;}
        }
        if(!Choose())return 2;
        Exception error=null;
        using(var form=new Form(){Text="DeepSeek Harness",Width=390,Height=134,StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,ControlBox=false}){
            form.Controls.Add(new Label(){Left=24,Top=22,Width=325,Text="正在安装 DeepSeek Harness 和内置创作引擎…"});
            form.Controls.Add(new ProgressBar(){Left=24,Top=52,Width=320,Height=12,Style=ProgressBarStyle.Marquee});
            form.Shown+=async (s,e)=>{try{await Task.Run((Action)Install);}catch(Exception ex){error=ex;}form.Close();};
            Application.Run(form);
        }
        if(error!=null){MessageBox.Show(error.Message,"安装未完成");return 1;}
        if(MessageBox.Show("DeepSeek Harness 已安装。首次启动需要解包运行环境，是否现在打开？","DeepSeek Harness",MessageBoxButtons.YesNo)==DialogResult.Yes)
            Process.Start(Path.Combine(Product,Version,"DeepSeekHarness.exe"));
        return 0;
    }
}
