---
type: source
status: reviewed
created: 2026-09-14
updated: 2026-09-14
sources: []
tags: [wikipedia, 機械学習]
source_url: https://ja.wikipedia.org/wiki/Inception_Score
license: CC BY-SA 4.0
retrieved: 2026-09-14
---
# Inception Score

Inception Score（IS）は、生成モデル（例えば敵対的生成ネットワーク（GAN））によって生成された画像の品質を評価するために使用されるアルゴリズムである。  
このスコアは、生成モデルによって生成された（通常は約30,000枚の）画像に対して、別個に訓練されたInception v3画像分類モデルの出力に基づいて計算される。
Inception Score は、以下の2つの条件が満たされるときに最大化される：

生成画像に対して Inception v3 モデルが予測するラベルのエントロピーが最小となる、すなわち分類器が各画像に対して自信を持って単一のラベルを予測する。これは、画像が「鮮明」または「明確」であるべきという望ましい性質を反映している。
分類器が予測するラベルが全体として均等に分布している。これは、生成された画像が「多様」であるべきという望ましさに対応する。
IS は、後に提案されたフレシェ開始距離（FID）によって部分的に置き換えられている。  
Inception Score は生成画像の分布のみを評価するが、FID は生成画像と実画像（「グラウンドトゥルース」）の分布を比較する。


## 定義

画像の空間 
  
    
      
        
          Ω
          
            X
          
        
      
    
    {\displaystyle \Omega _{X}}
  
 と、ラベルの空間 
  
    
      
        
          Ω
          
            Y
          
        
      
    
    {\displaystyle \Omega _{Y}}
  
 を考える。ラベル空間 
  
    
      
        
          Ω
          
            Y
          
        
      
    
    {\displaystyle \Omega _{Y}}
  
 は有限集合であるとする。
  
    
      
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle p_{gen}}
  
 を、評価対象となる 
  
    
      
        
          Ω
          
            X
          
        
      
    
    {\displaystyle \Omega _{X}}
  
 上の確率分布とする。識別器（discriminator）は次の型の関数とする：
  
    
      
        
          p
          
            d
            i
            s
          
        
        :
        
          Ω
          
            X
          
        
        →
        M
        (
        
          Ω
          
            Y
          
        
        )
      
    
    {\displaystyle p_{dis}:\Omega _{X}\to M(\Omega _{Y})}
  
ここで、
  
    
      
        M
        (
        
          Ω
          
            Y
          
        
        )
      
    
    {\displaystyle M(\Omega _{Y})}
  
 は 
  
    
      
        
          Ω
          
            Y
          
        
      
    
    {\displaystyle \Omega _{Y}}
  
 上の確率分布全体の集合を表す。任意の画像 
  
    
      
        x
      
    
    {\displaystyle x}
  
 およびラベル 
  
    
      
        y
      
    
    {\displaystyle y}
  
 に対して、
  
    
      
        
          p
          
            d
            i
            s
          
        
        (
        y
        
          |
        
        x
        )
      
    
    {\displaystyle p_{dis}(y|x)}
  
 は画像 
  
    
      
        x
      
    
    {\displaystyle x}
  
 にラベル 
  
    
      
        y
      
    
    {\displaystyle y}
  
 が対応する確率である。通常、この識別器はImageNetで訓練された Inception v3 ネットワークで実装される。

  
    
      
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle p_{gen}}
  
 に対する Inception Score は、次のように定義される：
  
    
      
        I
        S
        (
        
          p
          
            g
            e
            n
          
        
        ,
        
          p
          
            d
            i
            s
          
        
        )
        :=
        exp
        ⁡
        
          (
          
            
              
                E
              
              
                x
                ∼
                
                  p
                  
                    g
                    e
                    n
                  
                
              
            
            
              [
              
                
                  D
                  
                    K
                    L
                  
                
                
                  (
                  
                    
                      p
                      
                        d
                        i
                        s
                      
                    
                    (
                    ⋅
                    
                      |
                    
                    x
                    )
                    ‖
                    ∫
                    
                      p
                      
                        d
                        i
                        s
                      
                    
                    (
                    ⋅
                    
                      |
                    
                    x
                    )
                    
                      p
                      
                        g
                        e
                        n
                      
                    
                    (
                    x
                    )
                    d
                    x
                  
                  )
                
              
              ]
            
          
          )
        
      
    
    {\displaystyle IS(p_{gen},p_{dis}):=\exp \left(\mathbb {E} _{x\sim p_{gen}}\left[D_{KL}\left(p_{dis}(\cdot |x)\|\int p_{dis}(\cdot |x)p_{gen}(x)dx\right)\right]\right)}
  
同値な表現として、以下の式も与えられる：
  
    
      
        ln
        ⁡
        I
        S
        (
        
          p
          
            g
            e
            n
          
        
        ,
        
          p
          
            d
            i
            s
          
        
        )
        :=
        
          
            E
          
          
            x
            ∼
            
              p
              
                g
                e
                n
              
            
          
        
        
          [
          
            
              D
              
                K
                L
              
            
            
              (
              
                
                  p
                  
                    d
                    i
                    s
                  
                
                (
                ⋅
                
                  |
                
                x
                )
                ‖
                
                  
                    E
                  
                  
                    x
                    ∼
                    
                      p
                      
                        g
                        e
                        n
                      
                    
                  
                
                [
                
                  p
                  
                    d
                    i
                    s
                  
                
                (
                ⋅
                
                  |
                
                x
                )
                ]
              
              )
            
          
          ]
        
      
    
    {\displaystyle \ln IS(p_{gen},p_{dis}):=\mathbb {E} _{x\sim p_{gen}}\left[D_{KL}\left(p_{dis}(\cdot |x)\|\mathbb {E} _{x\sim p_{gen}}[p_{dis}(\cdot |x)]\right)\right]}
  

  
    
      
        ln
        ⁡
        I
        S
        (
        
          p
          
            g
            e
            n
          
        
        ,
        
          p
          
            d
            i
            s
          
        
        )
        :=
        H
        [
        
          
            E
          
          
            x
            ∼
            
              p
              
                g
                e
                n
              
            
          
        
        [
        
          p
          
            d
            i
            s
          
        
        (
        ⋅
        
          |
        
        x
        )
        ]
        ]
        −
        
          
            E
          
          
            x
            ∼
            
              p
              
                g
                e
                n
              
            
          
        
        [
        H
        [
        
          p
          
            d
            i
            s
          
        
        (
        ⋅
        
          |
        
        x
        )
        ]
        ]
      
    
    {\displaystyle \ln IS(p_{gen},p_{dis}):=H[\mathbb {E} _{x\sim p_{gen}}[p_{dis}(\cdot |x)]]-\mathbb {E} _{x\sim p_{gen}}[H[p_{dis}(\cdot |x)]]}
  
ここで 
  
    
      
        ln
        ⁡
        I
        S
      
    
    {\displaystyle \ln IS}
  
 はイェンセンの不等式により非負である。

擬似コード：入力：識別器 
  
    
      
        
          p
          
            d
            i
            s
          
        
      
    
    {\displaystyle p_{dis}}
  
  
入力：生成器 
  
    
      
        g
      
    
    {\displaystyle g}
  

生成器から画像 
  
    
      
        
          x
          
            i
          
        
      
    
    {\displaystyle x_{i}}
  
 をサンプリング
各 
  
    
      
        
          x
          
            i
          
        
      
    
    {\displaystyle x_{i}}
  
 に対して 
  
    
      
        
          p
          
            d
            i
            s
          
        
        (
        ⋅
        
          |
        
        
          x
          
            i
          
        
        )
      
    
    {\displaystyle p_{dis}(\cdot |x_{i})}
  
（ラベルの条件付き確率分布）を計算
すべての結果を集計し、
  
    
      
        
          
            
              p
              ^
            
          
        
        :=
        ∫
        
          p
          
            d
            i
            s
          
        
        (
        ⋅
        
          |
        
        x
        )
        
          p
          
            g
            e
            n
          
        
        (
        x
        )
        d
        x
      
    
    {\displaystyle {\hat {p}}:=\int p_{dis}(\cdot |x)p_{gen}(x)dx}
  
 の経験的推定を得る
さらに画像 
  
    
      
        
          x
          
            i
          
        
      
    
    {\displaystyle x_{i}}
  
 をサンプリングし、それぞれについて

  
    
      
        
          D
          
            K
            L
          
        
        
          (
          
            
              p
              
                d
                i
                s
              
            
            (
            ⋅
            
              |
            
            
              x
              
                i
              
            
            )
            ‖
            
              
                
                  p
                  ^
                
              
            
          
          )
        
      
    
    {\displaystyle D_{KL}\left(p_{dis}(\cdot |x_{i})\|{\hat {p}}\right)}
  
 を計算
結果を平均し、指数を取る

出力：計算結果を返す 


### 解釈

Inception Score が高いほど「優れている」と解釈される。これは、
  
    
      
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle p_{gen}}
  
 が「鮮明で明確な」画像集合であることを意味する。

  
    
      
        ln
        ⁡
        I
        S
        (
        
          p
          
            g
            e
            n
          
        
        ,
        
          p
          
            d
            i
            s
          
        
        )
        ∈
        [
        0
        ,
        ln
        ⁡
        N
        ]
      
    
    {\displaystyle \ln IS(p_{gen},p_{dis})\in [0,\ln N]}
  
  ここで 
  
    
      
        N
      
    
    {\displaystyle N}
  
 は可能なラベルの総数である。

  
    
      
        ln
        ⁡
        I
        S
        (
        
          p
          
            g
            e
            n
          
        
        ,
        
          p
          
            d
            i
            s
          
        
        )
        =
        0
      
    
    {\displaystyle \ln IS(p_{gen},p_{dis})=0}
  
 となるのは、ほとんどすべての 
  
    
      
        x
        ∼
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle x\sim p_{gen}}
  
 に対して次が成り立つときに限られる：

  
    
      
        
          p
          
            d
            i
            s
          
        
        (
        ⋅
        
          |
        
        x
        )
        =
        ∫
        
          p
          
            d
            i
            s
          
        
        (
        ⋅
        
          |
        
        x
        )
        
          p
          
            g
            e
            n
          
        
        (
        x
        )
        d
        x
      
    
    {\displaystyle p_{dis}(\cdot |x)=\int p_{dis}(\cdot |x)p_{gen}(x)dx}
  

つまり、
  
    
      
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle p_{gen}}
  
 が完全に「非識別的（indistinct）」であることを意味する。すなわち、
  
    
      
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle p_{gen}}
  
 からサンプリングされる任意の画像 
  
    
      
        x
      
    
    {\displaystyle x}
  
 に対して、識別器 
  
    
      
        
          p
          
            d
            i
            s
          
        
      
    
    {\displaystyle p_{dis}}
  
 は常に同じラベル分布を返すことになる。
Inception Score が最大値 
  
    
      
        N
      
    
    {\displaystyle N}
  
 を達成するのは、以下の2つの条件が同時に成り立つときに限られる：

ほとんどすべての 
  
    
      
        x
        ∼
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle x\sim p_{gen}}
  
 に対して、条件付き分布 
  
    
      
        
          p
          
            d
            i
            s
          
        
        (
        y
        
          |
        
        x
        )
      
    
    {\displaystyle p_{dis}(y|x)}
  
 は一つのラベルに集中している（すなわち、
  
    
      
        
          H
          
            y
          
        
        [
        
          p
          
            d
            i
            s
          
        
        (
        y
        
          |
        
        x
        )
        ]
        =
        0
      
    
    {\displaystyle H_{y}[p_{dis}(y|x)]=0}
  
）。これは、
  
    
      
        
          p
          
            g
            e
            n
          
        
      
    
    {\displaystyle p_{gen}}
  
 から生成されるすべての画像が、識別器によって明確に分類されることを意味する。
任意のラベル 
  
    
      
        y
      
    
    {\displaystyle y}
  
 に対して、生成画像がラベル 
  
    
      
        y
      
    
    {\displaystyle y}
  
 に分類される割合が 
  
    
      
        
          
            E
          
          
            x
            ∼
            
              p
              
                g
                e
                n
              
            
          
        
        [
        
          p
          
            d
            i
            s
          
        
        (
        y
        
          |
        
        x
        )
        ]
        =
        
          
            1
            N
          
        
      
    
    {\displaystyle \mathbb {E} _{x\sim p_{gen}}[p_{dis}(y|x)]={\frac {1}{N}}}
  
 である。これは、生成された画像が全ラベルに対して均等に分布していることを意味する。


## 参考文献

