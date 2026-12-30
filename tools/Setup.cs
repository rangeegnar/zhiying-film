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
[assembly: AssemblyVersion("0.1.5.0")]
internal static class Setup {
    const string Version="0.1.5";
    static readonly string Self=Assembly.GetExecutingAssembly().Location;
    static string Product,Desktop,Menu;
    static string Hex(byte[] d){return BitConverter.ToString(d).Replace("-","").ToLowerInvariant();}
    static string Hash(string f){using(var sha=SHA256.Create())using(var s=File.OpenRead(f))return Hex(sha.ComputeHash(s));}
    static void Link(string file,string exe){
        dynamic o=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic l=o.CreateShortcut(file);

        string previous=Path.Combine(Product,"0.1.4","DeepSeekHarness.exe");
        if(File.Exists(file)&&!String.Equals((string)l.TargetPath,exe,StringComparison.OrdinalIgnoreCase)&&!String.Equals((string)l.TargetPath,previous,StringComparison.OrdinalIgnoreCase))throw new IOException("同名快捷方式已存在，请先改名："+file);
        l.TargetPath=exe;l.Description="DeepSeek Harness · Film 1.3（本地集成版）";
        l.WorkingDirectory=Path.GetDirectoryName(exe);l.IconLocation=exe+",0";l.Save();
    }
    static void Install(){
        string dir=Path.Combine(Product,Version);
        string exe=Path.Combine(dir,"DeepSeekHarness.exe");
        Directory.CreateDirectory(Product);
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
           Directory.CreateDirectory(Desktop);Directory.CreateDirectory(Menu);
           Link(Path.Combine(Desktop,"DSH.lnk"),exe);
           Link(Path.Combine(Menu,"DSH.lnk"),exe);
        }finally{
            if(File.Exists(payload))File.Delete(payload);
            if(Directory.Exists(tmp)&&Path.GetDirectoryName(Path.GetFullPath(tmp))==Path.GetFullPath(Product)&&Path.GetFileName(tmp).StartsWith(".install-"))Directory.Delete(tmp,true);
        }
    }
    [STAThread] static int Main(string[] args){
        Application.EnableVisualStyles();
        bool silent=args.Contains("--silent"),test=args.Contains("--test");
        Product=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","ZhiYingFilm");
        Desktop=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        Menu=Environment.GetFolderPath(Environment.SpecialFolder.Programs);
        if(test){
           string parent=Path.Combine(Path.GetDirectoryName(Self),"install-check");
           Product=Path.Combine(parent,"ZhiYingFilm");Desktop=Path.Combine(parent,"Desktop");Menu=Path.Combine(parent,"Menu");
        }
        if(silent||test){
            try{Install();return 0;}catch(Exception e){File.WriteAllText(Path.Combine(Path.GetTempPath(),"DSH-Film-setup-error.txt"),e.Message);return 1;}
        }
        if(MessageBox.Show("安装 DeepSeek Harness "+Version+" 到当前用户？（本地集成版）\n\n需要 Windows x64、WSL 2 Ubuntu 和约 7 GB 可用空间。\n原 DeepSeek Harness 和已有项目不受影响。","安装 DeepSeek Harness",MessageBoxButtons.OKCancel,MessageBoxIcon.Information)!=DialogResult.OK)return 2;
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
